"""Opt-in, best-effort OTLP/HTTP JSON traces for the shared CLI (Python 3.9+ stdlib).

This is a small trace emitter, not a full OpenTelemetry SDK. It is never proof for
a lifecycle gate. Only fixed operation names, enums, counts, exit codes and opaque correlation IDs
are recorded; never command text, findings, paths, prompts, test names or credentials.
"""
import contextlib
import contextvars
import functools
import ipaddress
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
import urllib.request

_CURRENT = contextvars.ContextVar('aegisops_trace', default=None)
_TIMEOUT = 0.75
_MAX_SPANS = 128
_MAX_RESPONSE = 65536
_SEND_SLOTS = threading.BoundedSemaphore(4)
_COMMANDS = frozenset(('status', 'check', 'advance', 'next', 'verify', 'ci',
                       'config', 'approve', 'init', 'rules'))
_TRACEPARENT = re.compile(r'00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})')
_AUTHORITY = re.compile(r'(?:[a-zA-Z0-9._-]+|\[[0-9a-fA-F:.]+\])(?::[0-9]+)?')

_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')
_PATH = re.compile(r"/(?:[a-zA-Z0-9._~!$&'()*+,;=:@/-]|%[a-fA-F0-9]{2})*")


def _endpoint():
    if os.environ.get('AEGISOPS_TELEMETRY') != '1':
        return None
    url = os.environ.get('OTEL_EXPORTER_OTLP_TRACES_ENDPOINT', '')
    try:
        parsed = urllib.parse.urlsplit(url)
        # Check raw delimiters too. urlsplit discards empty queries and fragments
        # and urllib can unquote an encoded authority before connecting.
        if (parsed.scheme not in ('http', 'https') or not _PATH.fullmatch(parsed.path)
                or not _AUTHORITY.fullmatch(parsed.netloc) or parsed.port == 0
                or any(ch in '?#\\' or not 33 <= ord(ch) <= 126 for ch in url)):
            return None
        if parsed.netloc.startswith('['):
            ipaddress.IPv6Address(parsed.hostname)
        elif all(re.fullmatch(r'(?:[0-9]+|0x[0-9a-f]+)', label)
                 for label in parsed.hostname.rstrip('.').split('.')):
            if str(ipaddress.IPv4Address(parsed.hostname)) != parsed.hostname:
                return None
        else:
            hostname = parsed.hostname.removesuffix('.')
            if len(hostname) > 253 or not all(_LABEL.fullmatch(label) for label in hostname.split('.')):
                return None
        return url
    except ValueError:
        return None


def _id(size):
    value = secrets.token_hex(size)
    while not int(value, 16):
        value = secrets.token_hex(size)
    return value


def _parent():
    match = _TRACEPARENT.fullmatch(os.environ.get('AEGISOPS_TRACEPARENT', ''))
    if match and int(match[1], 16) and int(match[2], 16):
        return match[1], match[2], bool(int(match[3], 16) & 1)
    return _id(16), None, True


def _session_id():
    """Accept only an explicitly supplied, opaque, nonzero 128-bit session ID."""
    value = os.environ.get('AEGISOPS_SESSION_ID', '')
    return value if re.fullmatch(r'[0-9a-f]{32}', value) and int(value, 16) else None


def _attribute(key, value):
    if type(value) is bool:
        encoded = {'boolValue': value}
    elif type(value) is int:
        encoded = {'intValue': str(value)}
    else:
        encoded = {'stringValue': value}
    return {'key': key, 'value': encoded}


class _Span:
    def __init__(self, trace_id, parent, name, attrs):
        self.id = _id(8)
        self.session_id = _session_id()
        self.started = time.time_ns()
        self.clock = time.monotonic_ns()
        self.data = {
            'traceId': trace_id, 'spanId': self.id, 'name': name, 'kind': 1,
            'flags': 1, 'startTimeUnixNano': str(self.started),
            'attributes': [_attribute(k, v) for k, v in attrs.items()],
        }
        if parent:
            self.data['parentSpanId'] = parent

    def result(self, code, gate_failed=False):
        self.data['attributes'].append(_attribute('aegisops.exit_code', code))
        self.data['status'] = {'code': 2 if code or gate_failed else 1}

    def junit(self, summary):
        if not isinstance(summary, dict):
            return
        for key in ('cases', 'passed', 'failed', 'unreadable'):
            value = summary.get(key)
            if type(value) in (int, bool):
                self.data['attributes'].append(_attribute('aegisops.junit.' + key, value))

    def end(self):
        self.data['endTimeUnixNano'] = str(self.started + max(0, time.monotonic_ns() - self.clock))
        self.data.setdefault('status', {'code': 2})


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError('duplicate OTLP response field')
    return fields


def _invalid_constant(_):
    raise ValueError('non-finite JSON constant')


def _chunked_body(stream, limit):
    """Read a single-use HTTP response strictly. http.client tolerates EOF in trailers."""
    body = bytearray()
    framing = 65536

    def line():
        nonlocal framing
        raw = stream.readline(min(4096, framing))
        framing -= len(raw)
        if not raw.endswith(b'\r\n'):
            raise ValueError('incomplete HTTP chunk framing')
        return raw[:-2]

    while True:
        head = line()
        size = head.split(b';', 1)[0]
        if not re.fullmatch(b'[0-9a-fA-F]{1,16}', size):
            raise ValueError('invalid HTTP chunk')
        length = int(size, 16)
        if length == 0:
            while True:
                trailer = line()
                if not trailer:
                    return bytes(body)
                if b':' not in trailer or trailer.split(b':', 1)[0].lower() in (b'content-length', b'transfer-encoding'):
                    raise ValueError('invalid HTTP trailer')
        if length > limit - len(body):
            raise ValueError('invalid HTTP body length')
        part = stream.read(length)
        if len(part) != length or stream.read(2) != b'\r\n':
            raise ValueError('incomplete HTTP chunk')
        body.extend(part)


def read_body(response, limit):
    """Check explicit framing, including short reads that read(n) accepts at EOF."""
    headers = [(key.lower(), value) for key, value in response.getheaders()]
    lengths = [v for k, v in headers if k == 'content-length']
    encodings = [v.lower() for k, v in headers if k == 'transfer-encoding']
    if encodings and (lengths or encodings != ['chunked']):
        raise ValueError('ambiguous HTTP framing')
    if lengths and (len(lengths) != 1 or not re.fullmatch('[0-9]{1,10}', lengths[0])
                    or int(lengths[0]) > limit):
        raise ValueError('invalid HTTP body length')
    if encodings:
        return _chunked_body(response.fp, limit)
    body = response.read(limit + 1)
    if len(body) > limit or (lengths and len(body) != int(lengths[0])):
        raise ValueError('invalid HTTP body')
    return body


def _send(endpoint, payload):
    # No implicit proxy, redirect, authentication or environment headers.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    request = urllib.request.Request(endpoint, data=json.dumps(payload).encode('utf-8'),
                                     headers={'Content-Type': 'application/json'}, method='POST')
    with opener.open(request, timeout=_TIMEOUT) as response:
        if (response.status != 200 or len(response.headers.get_all('Content-Type', [])) != 1
                or response.headers.get_content_type() != 'application/json'):
            raise ValueError('unexpected OTLP response')
        body = read_body(response, _MAX_RESPONSE)
    result = json.loads(body.decode('utf-8'), object_pairs_hook=_unique_fields,
                        parse_constant=_invalid_constant)
    if not isinstance(result, dict):
        raise ValueError('invalid OTLP response')
    partial = result.get('partialSuccess')
    if partial is not None:
        if not isinstance(partial, dict):
            raise ValueError('invalid OTLP partial success')
        if not isinstance(partial.get('errorMessage', ''), str):
            raise ValueError('invalid OTLP warning message')
        rejected = partial.get('rejectedSpans', '0')
        if type(rejected) not in (int, str) or rejected not in (0, '0'):
            raise ValueError('OTLP receiver rejected spans')
    return result


def _export(endpoint, payload):
    """Limit caller wait even for DNS resolution or a slowly trickling response."""
    response = None
    failure = None

    def send():
        nonlocal response, failure
        try:
            response = _send(endpoint, payload)
        except Exception as error:
            failure = error
        finally:
            # A caller timeout does not cancel a blocked socket or resolver.
            _SEND_SLOTS.release()

    worker = threading.Thread(target=send, daemon=True)
    if not _SEND_SLOTS.acquire(blocking=False):
        raise TimeoutError('OTLP delivery capacity exhausted')
    try:
        worker.start()
    except Exception:
        _SEND_SLOTS.release()
        raise
    worker.join(_TIMEOUT)
    if worker.is_alive():
        raise TimeoutError('OTLP delivery timed out')
    if failure is not None:
        raise failure
    return response


def _payload(root, children):
    spans = [root.data] + children
    # Snapshot the session at root creation; apply it consistently to every
    # observation, including native tools and verification tiers. Do not mutate
    # span data or allow a child to override its root's session.
    if root.session_id:
        spans = [dict(span, attributes=[*span['attributes'], _attribute('session.id', root.session_id)])
                 for span in spans]
    return {'resourceSpans': [{
        'resource': {'attributes': [_attribute('service.name', 'aegisops-harness')]},
        'scopeSpans': [{'scope': {'name': 'aegisops.harness'}, 'spans': spans}],
    }]}


def probe():
    """Explicit diagnostic: send one synthetic span and require a valid receiver response.

    Unlike normal CLI telemetry, this diagnostic reports failures. It proves receiver
    acceptance only, not downstream persistence or a native agent execution.
    """
    endpoint = _endpoint()
    if not endpoint:
        raise ValueError('telemetry disabled or endpoint invalid')
    trace_id, parent, sampled = _parent()
    if not sampled:
        raise ValueError('telemetry suppressed by parent sampling')
    root = _Span(trace_id, parent, 'aegisops.telemetry.probe', {})
    root.result(0)
    root.end()
    response = _export(endpoint, _payload(root, []))
    # An initialized but empty partialSuccess (zero rejected spans and no
    # warning) is equivalent to full success in OTLP. _send rejects nonzero
    # rejectedSpans; preserve only the presence of a real warning, never its text.
    partial = response.get('partialSuccess') or {}
    return {'trace_id': root.data['traceId'], 'partial_success': bool(partial.get('errorMessage'))}


def record_result(span, code):
    # Never let telemetry change the authoritative command outcome.
    if span is not None:
        try:
            span.result(code)
        except Exception:
            pass


@contextlib.contextmanager
def command(name):
    """One trace for a parsed CLI command; disabled unless explicitly configured."""
    try:
        endpoint = _endpoint()
        if not endpoint or name not in _COMMANDS:
            root = None
        else:
            trace_id, parent, sampled = _parent()
            runtime = os.environ.get('AEGISOPS_RUNTIME', '')
            if runtime not in ('claude', 'codex'):
                runtime = 'unknown'
            root = (_Span(trace_id, parent, 'aegisops.aidlc.' + name,
                          {'aegisops.runtime': runtime, 'aegisops.command': name}) if sampled else None)
        children = []
    except Exception:
        root = None
    # An unsampled nested command must never attach tiers to the outer root.
    token = _CURRENT.set((root, children) if root is not None else None)
    try:
        yield root
    finally:
        _CURRENT.reset(token)
        if root is not None:
            try:
                root.end()
                if _endpoint() == endpoint:
                    _export(endpoint, _payload(root, children))
            except Exception:
                pass


def verification_tier(func):
    """Instrument the existing tier result without changing evidence or test execution."""
    @functools.wraps(func)
    def traced(spec, config, tier, timeout):
        active = _CURRENT.get()
        if active is None:
            return func(spec, config, tier, timeout)
        root, children = active
        if len(children) >= _MAX_SPANS - 1:
            return func(spec, config, tier, timeout)
        name = 'pinned' if tier is config else 'slow'
        try:
            span = _Span(root.data['traceId'], root.id, 'aegisops.verify.' + name,
                         {'aegisops.verification.tier': name})
        except Exception:
            return func(spec, config, tier, timeout)
        try:
            result = func(spec, config, tier, timeout)
            try:
                findings, code, _, junit = result
                span.result(code, any(level == 'FAIL' for level, _ in findings))
                span.junit(junit)
            except Exception:
                pass
            return result
        finally:
            try:
                span.end()
                children.append(span.data)
            except Exception:
                pass
    return traced
