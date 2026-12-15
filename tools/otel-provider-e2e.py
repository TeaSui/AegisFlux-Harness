#!/usr/bin/env python3
"""Exercise Collector egress using fresh synthetic data and loopback servers only."""
import argparse
import contextlib
from datetime import datetime, timedelta, timezone
import http.server
import json
import os
from pathlib import Path
import runpy
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

from otel_providers import _PENDING, Provider, collector, decode, require

FIXTURE = runpy.run_path(str(Path(__file__).with_name('otel-collector-e2e.py')))


class Receiver(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == '/api/public/projects':
            payload = {'data': [{'id': 'trial'}]}
        elif self.path == '/api/v1/sessions?name=trial&limit=2':
            payload = [{'name': 'trial', 'id': 'de1dfeca-1655-49e7-91a0-966a42c49f1e'}]
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())

    def do_POST(self):
        data = decode(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.hits.append((self.path, self.headers, data))
        self.send_response(307 if self.server.reject else 200)
        self.send_header('Location', '/redirected')
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(b'{}')


@contextlib.contextmanager
def receiver(name):
    with http.server.HTTPServer(('127.0.0.1', 0), Receiver) as server:
        server.hits = []
        server.reject = False
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            origin = f'http://127.0.0.1:{server.server_port}'
            yield server, Provider(name, origin, 'trial', secrets.token_hex(16), 'test')
        finally:
            server.shutdown()
            thread.join(2)


def synthetic(binary):
    port = FIXTURE['local_port']()
    with receiver('langfuse') as (first, lf), receiver('langsmith') as (second, ls), \
            tempfile.TemporaryDirectory() as directory, collector(binary, [lf, ls], port):
        repo = Path(directory)
        env = FIXTURE['fixture_environment'](repo)
        env.update(AEGISOPS_TELEMETRY='1', OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=f'http://127.0.0.1:{port}/v1/traces')
        FIXTURE['probe'](env, repo, 0)
        await_hits(first, second, 1)
        second.reject = True
        FIXTURE['probe'](env, repo, 0)
        await_hits(first, second, 2)
        first.reject, second.reject = True, False
        FIXTURE['probe'](env, repo, 0)
        await_hits(first, second, 3)
        env['AEGISOPS_TRACEPARENT'] = '00-' + secrets.token_hex(16) + '-1111111111111111-01'
        env['AEGISOPS_SESSION_ID'] = secrets.token_hex(16)
        fixture = FIXTURE['make_fixture'](repo, env)
        FIXTURE['cli'](fixture, env, 0)
        await_hits(first, second, 4)
        for server, target, path, forbidden in (
                (first, lf, '/api/public/otel/v1/traces', 'x-api-key'),
                (second, ls, '/otel/v1/traces', 'Authorization')):
            require(len(server.hits) == 4)
            for actual, headers, body in server.hits:
                require(actual == path and forbidden not in headers and 'X-AegisOps-Route' not in headers)
                require(all(headers.get(k) == v for k, v in target.headers.items()))
                require(FIXTURE['MARKER'] not in json.dumps(body))
            spans = server.hits[-1][2]['resourceSpans'][0]['scopeSpans'][0]['spans']
            root, fast, slow = spans
            require(root['name'] == 'aegisops.aidlc.ci')
            require(all(s['parentSpanId'] == root['spanId'] for s in (fast, slow)))
            require(all(FIXTURE['attributes'](s)['session.id'] == env['AEGISOPS_SESSION_ID'] for s in spans))
            if target.name == 'langsmith':
                for tier in (fast, slow):
                    attrs = FIXTURE['attributes'](tier)
                    for key in ('cases', 'passed', 'failed', 'unreadable'):
                        require(attrs['langsmith.metadata.aegisops_junit_' + key] == attrs['aegisops.junit.' + key])
        first.reject = False
        events = [{'type': 'turn.started'}, {'type': 'turn.completed',
                  'usage': {'input_tokens': 42, 'output_tokens': 3}, 'text': FIXTURE['MARKER']}]
        subprocess.run([sys.executable, str(Path(__file__).resolve().with_name('otel-native.py')), 'codex'],
                       input=''.join(json.dumps(e) + '\n' for e in events), text=True,
                       env=env, cwd=repo, timeout=10, check=True)
        await_hits(first, second, 5)
        for server in (first, second):
            data = server.hits[-1][2]
            require(FIXTURE['MARKER'] not in json.dumps(data))
            agent, = data['resourceSpans'][0]['scopeSpans'][0]['spans']
            require(agent['name'] == 'aegisops.agent')
            require(FIXTURE['attributes'](agent)['gen_ai.usage.input_tokens'] == 42)
            require(FIXTURE['attributes'](agent)['session.id'] == env['AEGISOPS_SESSION_ID'])
        # Hold one destination's complete sender budget while the other accepts a new probe.
        with contextlib.ExitStack() as saturated:
            for _ in range(4):
                require(_PENDING['langfuse'].acquire(timeout=1))
                saturated.callback(_PENDING['langfuse'].release)
            FIXTURE['probe'](env, repo, 0)
            await_hits(first, second, 5, 6)
            require(len(first.hits) == 5)
        counts = len(first.hits), len(second.hits)
        env.pop('AEGISOPS_TELEMETRY')
        FIXTURE['cli'](fixture, env, 0)
        time.sleep(0.3)
        require(counts == (len(first.hits), len(second.hits)))
        print('Both synthetic routes confirmed, including redirects, saturation, isolation and opt-out')


def await_hits(first, second, count, second_count=None):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        if len(first.hits) >= count and len(second.hits) >= (second_count or count):
            return
        time.sleep(0.05)
    raise RuntimeError('missing Collector delivery')


def live(binary, output):
    target = Provider.configured('langfuse')
    require(target.origin.startswith('http://127.0.0.1:'))
    output.mkdir(mode=0o700)
    port = FIXTURE['local_port']()
    with tempfile.TemporaryDirectory() as directory, collector(binary, [target], port):
        work = Path(directory)
        env = FIXTURE['fixture_environment'](work)
        repo = FIXTURE['make_fixture'](work, env)
        cli = [sys.executable, FIXTURE['CLI']]
        run = FIXTURE['run']
        require(run(cli + ['init', 'trial', '--key', 'TRI'], env, repo).returncode == 0)
        (repo / 'docs/specs/trial/spec.md').write_text(
            '# SPEC: Trial\n\n## Goal\nSynthetic check\n\n## Context\nIsolated fixture\n\n'
            '## Constraints\nNo private data\n\n## Acceptance Criteria\n'
            '- [ ] TRI-1: Synthetic contract (Verify: test)\n\n## Non-Goals\nProduction\n')
        fixture = repo / 'fixture.py'
        fixture.write_text(fixture.read_text().replace(FIXTURE['MARKER'], 'test_tri_1_synthetic'))
        for args in (['git', 'add', '.'], ['git', 'commit', '-qm', 'synthetic trial']):
            require(run(args, env, repo).returncode == 0)
        session = secrets.token_hex(16)
        trace_ids = set()
        started = datetime.now(timezone.utc) - timedelta(minutes=1)
        for expected in (0, 1):
            trace = secrets.token_hex(16)
            trace_ids.add(trace)
            env.update(AEGISOPS_TELEMETRY='1', AEGISOPS_TRACEPARENT=f'00-{trace}-1111111111111111-01',
                       OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=f'http://127.0.0.1:{port}/v1/traces',
                       OTEL_E2E_FAIL=str(expected), AEGISOPS_SESSION_ID=session)
            result = run(cli + ['verify', 'trial', '--json'], env, repo)
            require(result.returncode == expected)
            for attempt in range(15):
                try:
                    code, _ = target.lookup(trace)
                    break
                except ValueError:
                    if attempt == 14:
                        raise
                    time.sleep(1)
            require(code == expected)
            outcome = decode(result.stdout.encode())
            safe = {k: outcome[k] for k in ('command', 'passes', 'exit', 'command_exit', 'junit')}
            if 'slow_exit' in outcome:
                safe['slow_exit'] = outcome['slow_exit']
            (output / f'run{code}.json').write_text(json.dumps({'trace': trace, 'outcome': safe}))
            print('Confirmed synthetic Langfuse verification', trace, 'exit', code)
        # Read the actual session back: both distinct traces must be discoverable
        # under the same session, with every returned observation in this project.
        query = urllib.parse.urlencode({'fields': 'core,basic', 'limit': 100, 'sessionId': session,
                                       'fromStartTime': started.isoformat(),
                                       'toStartTime': (datetime.now(timezone.utc) + timedelta(minutes=1)).isoformat()})
        for attempt in range(15):
            try:
                status, response = target.request('/api/public/v2/observations?' + query)
                require(status == 200 and not response.get('meta', {}).get('cursor'))
                rows = response['data']
                require({row['traceId'] for row in rows} == trace_ids)
                require(all(row.get('sessionId') == session and row['projectId'] == target.project for row in rows))
                require({row['traceId'] for row in rows if row.get('name') == 'aegisops.aidlc.verify'} == trace_ids)
                break
            except ValueError:
                if attempt == 14:
                    raise
                time.sleep(1)
        print('Confirmed two synthetic Langfuse traces in one session', session)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collector', default='otelcol-contrib')
    parser.add_argument('--live-langfuse', type=Path, help='new directory for local test result bindings')
    args = parser.parse_args()
    binary = shutil.which(args.collector)
    require(binary)
    version = subprocess.run([os.path.abspath(binary), '--version'], timeout=5, env={'PATH': os.defpath},
                             text=True, capture_output=True)
    require(version.returncode == 0 and (version.stdout.strip() or version.stderr.strip())
            == 'otelcol-contrib version 0.167.0')
    synthetic(os.path.abspath(binary))
    if args.live_langfuse:
        live(os.path.abspath(binary), args.live_langfuse)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        sys.exit('Provider integration check failed. No readback confirmed for the complete run.')
