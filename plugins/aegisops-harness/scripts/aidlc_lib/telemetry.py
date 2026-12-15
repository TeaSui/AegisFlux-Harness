"""Opt-in, best-effort OTLP/HTTP JSON traces for the shared CLI (Python 3.9+ stdlib).

This is a small trace emitter, not a full OpenTelemetry SDK. It is never proof for
a lifecycle gate. Only fixed operation names, enums, counts and exit codes are
recorded; never command text, findings, paths, prompts, test names or credentials.
"""
import contextlib
import contextvars
import functools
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
_COMMANDS = frozenset(('status', 'check', 'advance', 'next', 'verify', 'ci',
                       'config', 'approve', 'init', 'rules'))
_TRACEPARENT = re.compile(r'00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})')


def _endpoint():
    if os.environ.get('AEGISOPS_TELEMETRY') != '1':
        return None
    url = os.environ.get('OTEL_EXPORTER_OTLP_TRACES_ENDPOINT', '')
    try:
        parsed = urllib.parse.urlsplit(url)
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname
                or parsed.username is not None or parsed.password is not None
                or parsed.query or parsed.fragment or not parsed.path
                or any(ch.isspace() or ord(ch) < 32 for ch in url)):
            return None
        _ = parsed.port  # invalid ports must not escape into the gate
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


def _send(endpoint, payload):
    # No implicit proxy, redirect, authentication or environment headers.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    request = urllib.request.Request(endpoint, data=json.dumps(payload).encode('utf-8'),
                                     headers={'Content-Type': 'application/json'}, method='POST')
    with opener.open(request, timeout=_TIMEOUT):
        pass


def _export(endpoint, payload):
    """One bounded best-effort flush; no retries or output, even if DNS stalls."""
    def send():
        try:
            _send(endpoint, payload)
        except Exception:
            pass
    try:
        worker = threading.Thread(target=send, daemon=True)
        worker.start()
        worker.join(_TIMEOUT)
    except Exception:
        pass


@contextlib.contextmanager
def command(name):
    """One trace for a parsed CLI command; disabled unless explicitly configured."""
    endpoint = _endpoint()
    if not endpoint or name not in _COMMANDS:
        yield None
        return
    trace_id, parent, sampled = _parent()
    if not sampled:
        yield None
        return
    runtime = os.environ.get('AEGISOPS_RUNTIME', '')
    if runtime not in ('claude', 'codex'):
        runtime = 'unknown'
    root = _Span(trace_id, parent, 'aegisops.aidlc.' + name,
                 {'aegisops.runtime': runtime, 'aegisops.command': name})
    children = []
    token = _CURRENT.set((root, children))
    try:
        yield root
    finally:
        _CURRENT.reset(token)
        root.end()
        payload = {'resourceSpans': [{
            'resource': {'attributes': [_attribute('service.name', 'aegisops-harness')]},
            'scopeSpans': [{'scope': {'name': 'aegisops.harness'}, 'spans': [root.data] + children}],
        }]}
        _export(endpoint, payload)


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
        span = _Span(root.data['traceId'], root.id, 'aegisops.verify.' + name,
                     {'aegisops.verification.tier': name})
        try:
            result = func(spec, config, tier, timeout)
            findings, code, _, junit = result
            span.result(code, any(level == 'FAIL' for level, _ in findings))
            span.junit(junit)
            return result
        finally:
            span.end()
            children.append(span.data)
    return traced
