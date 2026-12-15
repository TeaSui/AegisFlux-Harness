"""Provider-side helpers. Never import provider credentials into a Harness run."""
import base64
import contextlib
from datetime import datetime
import hmac
import http.client
import http.server
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'plugins/aegisops-harness/scripts'))
from aidlc_lib.telemetry import read_body

ORIGINS = {
    'langfuse': ('https://cloud.langfuse.com', 'https://us.cloud.langfuse.com',
                 'https://jp.cloud.langfuse.com', 'https://hipaa.cloud.langfuse.com'),
    'langsmith': ('https://api.smith.langchain.com', 'https://eu.api.smith.langchain.com'),
}
TRACE_PATH = {'langfuse': '/api/public/otel/v1/traces', 'langsmith': '/otel/v1/traces'}


class Rejected(ValueError):
    """The server definitively refused the current request."""


def require(condition):
    if not condition:
        raise ValueError('invalid provider configuration or data')


def routes(selected, receiver, relay):
    """Generate a dedicated Collector config. Only an ephemeral route key crosses processes."""
    require(selected and len(set(selected)) == len(selected) and set(selected) <= ORIGINS.keys())
    require(0 < receiver < 65536 and 0 < relay < 65536 and receiver != relay)
    exporters = {}
    for name in selected:
        exporters['otlp_http/' + name] = {
            'traces_endpoint': f'http://127.0.0.1:{relay}/{name}',
            'encoding': 'json', 'compression': 'none',
            'headers': {'X-AegisOps-Route': '$' + '{env:AEGISOPS_ROUTE}'},
            'timeout': '6s', 'retry_on_failure': {'enabled': False},
            'sending_queue': {'enabled': True, 'queue_size': 16, 'num_consumers': 1},
        }
    return {
        'receivers': {'otlp': {'protocols': {'http': {
            'endpoint': f'127.0.0.1:{receiver}', 'max_request_body_size': 524288}}}},
        'exporters': exporters,
        'service': {'pipelines': {'traces': {'receivers': ['otlp'], 'exporters': list(exporters)}}},
    }


def _unique(pairs):
    values = dict(pairs)
    require(len(pairs) == len(values))
    return values


def decode(data):
    def invalid(_):
        raise ValueError('invalid constant')
    return json.loads(data.decode('utf-8'), object_pairs_hook=_unique, parse_constant=invalid)


_PENDING = {name: threading.BoundedSemaphore(4) for name in ORIGINS}


def _bounded(name, call, timeout):
    slots = _PENDING[name]
    # A socket timeout alone cannot bound a slow response or a stalled DNS lookup.
    result = []

    def run():
        try:
            result.append(call())
        except Rejected:
            result.append(Rejected)
        except Exception:
            pass
        finally:
            slots.release()

    require(0 < timeout <= 6 and slots.acquire(blocking=False))
    thread = threading.Thread(target=run, daemon=True)
    try:
        thread.start()
    except RuntimeError:
        slots.release()
        raise
    thread.join(timeout)
    require(not thread.is_alive() and result)
    if result[0] is Rejected:
        raise Rejected('provider refused request')
    return result[0]


def _uuid(value):
    # uuid.UUID can include the untrusted input in its ValueError.
    require(isinstance(value, str) and re.fullmatch(
        r'[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}', value)
        and value != '00000000-0000-0000-0000-000000000000')
    return value


class Provider:
    def __init__(self, name, origin, project, key, public=None):
        require(name in ORIGINS)
        local = re.fullmatch(r'http://127\.0\.0\.1:([1-9][0-9]{0,4})', origin)
        require(origin in ORIGINS[name] or local and int(local[1]) <= 65535)
        require(re.fullmatch(r'[a-zA-Z0-9_.-]{1,128}', project))
        require(re.fullmatch(r'[!-~]{1,512}', key))
        self.name, self.origin, self.project = name, origin, project
        self._project_id = None
        if name == 'langfuse':
            require(public and re.fullmatch(r'[a-zA-Z0-9_-]{1,256}', public))
            basic = base64.b64encode((public + ':' + key).encode()).decode()
            self.headers = {'Authorization': 'Basic ' + basic}
        else:
            self.headers = {'x-api-key': key}

    @classmethod
    def configured(cls, name):
        require(name in ORIGINS and os.environ.get('AEGISOPS_TELEMETRY') == '1')
        prefix = name.upper()
        return cls(name, os.environ[prefix + '_ENDPOINT'], os.environ[prefix + '_PROJECT'],
                   os.environ['LANGFUSE_SECRET_KEY' if name == 'langfuse' else 'LANGSMITH_API_KEY'],
                   os.environ.get('LANGFUSE_PUBLIC_KEY'))

    def request(self, path, body=None, *, timeout=4, trace=False, allow_missing=False):
        """Fixed-origin transport. No redirects, implicit proxies or response logging."""
        target = urllib.parse.urlsplit(self.origin)
        require(path.startswith('/') and not path.startswith('//'))
        headers = dict(self.headers, **{'Content-Type': 'application/json', 'Accept': 'application/json'})
        if self.name == 'langsmith' and trace:
            headers['Langsmith-Project'] = self.project
        encoded = None if body is None else json.dumps(body, allow_nan=False).encode()

        def send():
            factory = http.client.HTTPSConnection if target.scheme == 'https' else http.client.HTTPConnection
            conn = factory(target.hostname, target.port, timeout=timeout)
            try:
                conn.request('GET' if encoded is None else 'POST', path, encoded, headers)
                with conn.getresponse() as response:
                    if response.status in (401, 403):
                        raise Rejected()
                    if allow_missing and body is None and response.status == 404:
                        return 404, {}
                    require(response.status in (200, 201, 202, 207))
                    raw = read_body(response, 524288)
                    data = decode(raw)
                    require(isinstance(data, dict) or (path.startswith('/api/v1/sessions?') and isinstance(data, list)))
                    return response.status, data
            finally:
                conn.close()
        return _bounded(self.name, send, timeout)

    def confirm_project(self):
        """Bind the credentials before forwarding any spans. Fail closed on ambiguity."""
        if self._project_id is None:
            if self.name == 'langfuse':
                status, response = self.request('/api/public/projects')
                require(status == 200 and [row['id'] for row in response['data']] == [self.project])
                self._project_id = self.project
            else:
                status, rows = self.request('/api/v1/sessions?name=' + self.project + '&limit=2')
                require(status == 200 and isinstance(rows, list) and len(rows) == 1
                        and rows[0]['name'] == self.project)
                self._project_id = _uuid(rows[0]['id'])
        return self._project_id

    def lookup(self, trace, run=None, project_id=None, *, tiers=None, junit=None):
        _identifier(trace, 32)
        if self.name == 'langfuse':
            status, response = self.request('/api/public/v2/observations?fields=core,basic,metadata'
                                            '&limit=100&traceId=' + trace)
            require(status == 200 and not response.get('meta', {}).get('cursor'))
            rows = [r for r in response['data'] if r.get('name') == 'aegisops.aidlc.verify']
            require(len(rows) == 1)
            row = rows[0]
            require(row['traceId'] == trace and row['projectId'] == self.project)
            meta = row['metadata']
            require(meta.get('attributes.aegisops.command') == 'verify')
            code = meta.get('attributes.aegisops.exit_code')
            require(row.get('level') == ('ERROR' if code else 'DEFAULT'))
            when = row['startTime']
            if tiers:
                parent = _identifier(row.get('id'), 16)
                children = [c for c in response['data'] if c.get('parentObservationId') == parent]
                require(len(children) == len(tiers))
                ids = {_identifier(child.get('id'), 16) for child in children}
                require(parent not in ids and len(ids) == len(children))
                for child in children:
                    require(child.get('traceId') == trace and child.get('projectId') == self.project)
                _match_tiers(tiers, junit, [(c['name'], c['metadata']) for c in children], 'attributes.aegisops.')
        else:
            for value in (run, project_id):
                _uuid(value)
            require(self.confirm_project() == project_id)
            status, row = self.request('/api/v1/runs/' + run)
            require(status == 200 and row['id'] == run and row['session_id'] == project_id
                    and row['name'] == 'aegisops.aidlc.verify')
            meta = row['extra']['metadata']
            require(meta.get('aegisops_trace_id') == trace)
            code = meta.get('aegisops_exit_code')
            when = row['start_time']
            if tiers:
                ids = row.get('direct_child_run_ids')
                require(isinstance(ids, list) and len(ids) == len(tiers) <= 2)
                children = []
                require(len({_uuid(child) for child in ids}) == len(ids) and run not in ids)
                for child in ids:
                    status, item = self.request('/api/v1/runs/' + child)
                    require(status == 200 and item['id'] == child and item['parent_run_id'] == run
                            and item['session_id'] == project_id)
                    fields = item['extra']['metadata']
                    require(fields.get('aegisops_trace_id') == trace)
                    children.append((item['name'], fields))
                _match_tiers(tiers, junit, children, 'aegisops_')
        require(type(code) is int and code in (0, 1))
        require(isinstance(when, str) and len(when) < 48)
        try:
            timestamp = datetime.fromisoformat(when.replace('Z', '+00:00'))
        except ValueError:
            raise ValueError('invalid operation timestamp') from None
        require(timestamp.tzinfo is not None)
        return code, when

    def export(self, payload):
        self.confirm_project()
        if self.name == 'langsmith':
            for group in payload.get('resourceSpans', []):
                for scope in group['scopeSpans']:
                    for span in scope['spans']:
                        attrs = span['attributes']
                        attrs.append({'key': 'langsmith.metadata.aegisops_trace_id',
                                      'value': {'stringValue': span['traceId']}})
                        for item in list(attrs):
                            if item['key'] == 'aegisops.exit_code' or item['key'].startswith('aegisops.junit.'):
                                attrs.append({'key': 'langsmith.metadata.' + item['key'].replace('.', '_'),
                                              'value': item['value']})
        status, response = self.request(TRACE_PATH[self.name], payload, trace=True)
        require(status == 200)
        partial = response.get('partialSuccess', {})
        require(isinstance(partial, dict) and str(partial.get('rejectedSpans', 0)) == '0')


def _match_tiers(expected, junit, children, prefix):
    # A merged summary can still contain fast-tier totals when a slow report was missing.
    require(len(children) == len(expected) and isinstance(junit, dict))
    totals = dict(cases=0, passed=0, failed=0)
    observed = {}
    report = prefix + ('junit.' if prefix.endswith('.') else 'junit_')
    for name, fields in children:
        code = fields.get(prefix + 'exit_code')
        require(type(code) is int and fields.get(report + 'unreadable') is False)
        observed[name] = code
        counts = {k: fields.get(report + k) for k in totals}
        require(all(type(n) is int and n >= 0 for n in counts.values()))
        require(0 < counts['passed'] + counts['failed'] <= counts['cases'])
        for key in totals:
            totals[key] += counts[key]
    require(observed == expected and all(junit.get(k) == v for k, v in totals.items()))


COMMANDS = ('status', 'check', 'advance', 'next', 'verify', 'ci', 'config', 'approve', 'init', 'rules')
OPERATIONS = {'aegisops.aidlc.' + cmd for cmd in COMMANDS} | {
    'aegisops.agent', 'aegisops.tool', 'aegisops.verify.pinned', 'aegisops.verify.slow', 'aegisops.telemetry.probe'}
ENUMS = {'aegisops.runtime': ('claude', 'codex', 'unknown'), 'aegisops.command': COMMANDS,
         'aegisops.tool.category': ('shell', 'read', 'edit', 'agent', 'other'),
         'aegisops.verification.tier': ('pinned', 'slow'), 'aegisops.cost.source': ('runtime', 'rate_card')}
COUNTS = {'gen_ai.usage.' + name for name in ('input_tokens', 'output_tokens', 'cache_read.input_tokens',
                                             'cache_write.input_tokens', 'reasoning.output_tokens')} | {
    'aegisops.junit.cases', 'aegisops.junit.passed', 'aegisops.junit.failed', 'aegisops.exit_code'}


def _fields(items):
    result = {}
    for item in items:
        key, value = item['key'], item['value']
        require(key not in result)
        if key in ENUMS:
            require(value.get('stringValue') in ENUMS[key])
            result[key] = {'stringValue': value['stringValue']}
        elif key == 'session.id':
            result[key] = {'stringValue': _identifier(value.get('stringValue'), 32)}
        elif key in COUNTS:
            n = str(value['intValue'])
            require(re.fullmatch(r'-?[0-9]{1,16}', n) and (key == 'aegisops.exit_code' or int(n) >= 0))
            result[key] = {'intValue': n}
        elif key == 'aegisops.cost.usd':
            n = value['doubleValue']
            require(type(n) in (float, int) and 0 <= n <= 10**12)
            result[key] = {'doubleValue': n}
        elif key == 'aegisops.junit.unreadable':
            require(type(value['boolValue']) is bool)
            result[key] = {'boolValue': value['boolValue']}
    return [{'key': k, 'value': v} for k, v in result.items()]


def _identifier(value, length):
    require(isinstance(value, str) and len(value) == length and re.fullmatch('[0-9a-f]+', value)
            and int(value, 16))
    return value


def sanitize(data):
    """Reconstruct allowed fields. Never forward arbitrary OTLP objects or text."""
    spans = []
    service = {'key': 'service.name', 'value': {'stringValue': 'aegisops-harness'}}
    for group in data['resourceSpans']:
        require(service in group['resource']['attributes'])
        for scope in group['scopeSpans']:
            require(scope['scope']['name'] == 'aegisops.harness')
            for raw in scope['spans']:
                require(len(spans) < 128 and raw['name'] in OPERATIONS)
                first, last = (str(raw[k]) for k in ('startTimeUnixNano', 'endTimeUnixNano'))
                require(all(re.fullmatch('[0-9]{1,19}', v) for v in (first, last)) and int(last) >= int(first))
                status = raw['status']['code']
                require(type(status) is int and status in (1, 2))
                span = {'name': raw['name'], 'kind': 1, 'status': {'code': status},
                        'traceId': _identifier(raw['traceId'], 32), 'spanId': _identifier(raw['spanId'], 16),
                        'startTimeUnixNano': first, 'endTimeUnixNano': last,
                        'attributes': _fields(raw.get('attributes', []))}
                if raw.get('parentSpanId'):
                    span['parentSpanId'] = _identifier(raw['parentSpanId'], 16)
                spans.append(span)
    require(spans)
    return {'resourceSpans': [{'resource': {'attributes': [service]},
                               'scopeSpans': [{'scope': {'name': 'aegisops.harness'}, 'spans': spans}]}]}


class Relay(http.server.ThreadingHTTPServer):
    """Private Collector egress only. Drop excess requests before creating a worker."""
    slots = threading.BoundedSemaphore(8)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            request.settimeout(5)
            super().process_request(request, address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def handle_error(self, request, address):
        pass


class Forward(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        try:
            require(hmac.compare_digest(self.headers.get('X-AegisOps-Route', ''), self.server.token))
            provider = self.server.targets[self.path]
            length = int(self.headers['Content-Length'])
            require(0 < length <= 524288 and 'Transfer-Encoding' not in self.headers)
            body = self.rfile.read(length)
            require(len(body) == length)
            provider.export(sanitize(decode(body)))
            status = 200
        except Exception:
            status = 400
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', '2')
        self.end_headers()
        self.wfile.write(b'{}')


@contextlib.contextmanager
def collector(binary, providers, port):
    """Run a dedicated loopback Collector without provider secrets in its environment."""
    require(providers and len(providers) == len({p.name for p in providers}))
    for provider in providers:
        provider.confirm_project()
    with Relay(('127.0.0.1', 0), Forward) as relay, tempfile.TemporaryDirectory() as home:
        relay.targets = {'/' + p.name: p for p in providers}
        relay.token = secrets.token_hex(32)
        config = routes([p.name for p in providers], port, relay.server_port)
        path = os.path.join(home, 'collector.yaml')
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(config, f)
        env = {'HOME': home, 'PATH': os.defpath, 'AEGISOPS_ROUTE': relay.token}
        with subprocess.Popen([binary, '--config', path], env=env, cwd=home,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
            worker = threading.Thread(target=relay.serve_forever, daemon=True)
            worker.start()
            try:
                deadline = time.monotonic() + 20
                while process.poll() is None and time.monotonic() < deadline:
                    try:
                        with socket.create_connection(('127.0.0.1', port), timeout=0.3):
                            break
                    except OSError:
                        time.sleep(0.1)
                else:
                    raise RuntimeError('Collector failed to start')
                yield process
            finally:
                if process.poll() is None:
                    process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                relay.shutdown()
                worker.join(2)
                require(process.returncode == 0)
