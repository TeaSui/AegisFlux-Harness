#!/usr/bin/env python3
"""Real, local Collector E2E using only a synthetic Git repository.

Run with an installed otelcol-contrib binary. This tests the shared Harness
CLI, not native Claude/Codex plugin hooks or an external production backend.
It never changes the source checkout, AIDLC stage or pinned lifecycle suite.
"""
import argparse
import json
import os
import pathlib
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
CLI = ROOT / 'plugins' / 'aegisops-harness' / 'scripts' / 'aidlc.py'
SMOKE = ROOT / 'tools' / 'otel-smoke.py'
MARKER = 'OTEL_E2E_PRIVATE_SENTINEL'
PARENT = 'f' * 16

FIXTURE = """import os
import pathlib
import sys

tier = sys.argv[1]
bad = tier == 'fast' and os.environ.get('OTEL_E2E_FAIL') == '1'
marker = 'OTEL_E2E_PRIVATE_SENTINEL'
case = '<testcase classname="' + marker + '" name="' + marker + '">' + (
    '<failure message="' + marker + '"/>' if bad else '') + '</testcase>'
pathlib.Path('reports').mkdir(exist_ok=True)
pathlib.Path('reports', tier + '.xml').write_text('<testsuite>' + case + '</testsuite>')
print(marker)
sys.exit(1 if bad else 0)
"""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def fixture_environment(work):
    home = work / 'home'
    home.mkdir()
    env = {'PATH': os.environ.get('PATH', os.defpath), 'HOME': str(home),
           'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1',
           'GIT_AUTHOR_NAME': 'Synthetic fixture', 'GIT_AUTHOR_EMAIL': 'fixture@example.invalid',
           'GIT_COMMITTER_NAME': 'Synthetic fixture', 'GIT_COMMITTER_EMAIL': 'fixture@example.invalid',
           'PYTHONDONTWRITEBYTECODE': '1'}
    return env


def run(args, env, cwd, timeout=30):
    return subprocess.run([str(a) for a in args], cwd=cwd, env=env, text=True,
                          capture_output=True, timeout=timeout)


def make_fixture(work, env):
    repo = work / MARKER
    repo.mkdir()
    (repo / '.gitignore').write_text('reports/\n', encoding='utf-8')
    (repo / 'fixture.py').write_text(FIXTURE, encoding='utf-8')
    command = shlex.quote(sys.executable) + ' fixture.py '
    config = {'schema': 1, 'verify': {'tiers': {
        'fast': {'cmd': command + 'fast', 'junit': 'reports/fast.xml'},
        'slow': {'cmd': command + 'slow', 'junit': 'reports/slow.xml'},
    }}}
    (repo / '.aidlc.json').write_text(json.dumps(config), encoding='utf-8')
    for args in (('init', '-q', '-b', 'main'), ('add', '.'), ('commit', '-qm', 'synthetic fixture')):
        result = run(['git', *args], env, repo)
        require(result.returncode == 0, 'fixture git setup failed: ' + result.stderr)
    return repo


def local_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def wait_ready(process, port):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        require(process.poll() is None, 'Collector exited during startup; see collector.log')
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError('Collector did not listen within 30 seconds')


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
            raise RuntimeError('Collector did not shut down cleanly')
    require(process.returncode == 0, 'Collector failed; see collector.log')


def cli(repo, env, expected):
    result = run([sys.executable, CLI, 'ci', '--repo', repo, '--base', 'main',
                  '--branch', 'main', '--timeout', '15', '--json'], env, repo)
    require(result.returncode == expected, 'unexpected CLI exit: ' + result.stdout + result.stderr)
    payload = json.loads(result.stdout)
    require(payload['exit'] == expected, 'JSON exit mismatch')
    require(not result.stderr, 'unexpected CLI stderr')
    return result.returncode, payload


def probe(env, repo, expected):
    result = run([sys.executable, SMOKE], env, repo)
    require(result.returncode == expected, 'smoke exit mismatch: ' + result.stdout + result.stderr)
    payload = json.loads(result.stdout)
    require(payload['accepted'] is (expected == 0), 'smoke acceptance mismatch')
    return payload


def read_spans(file):
    raw = file.read_text(encoding='utf-8')
    require(MARKER not in raw, 'synthetic private marker leaked')
    spans = []
    for line in raw.splitlines():
        for resource in json.loads(line)['resourceSpans']:
            require(attributes(resource['resource']) == {'service.name': 'aegisops-harness'},
                    'unexpected resource attributes')
            for scope in resource['scopeSpans']:
                require(scope['scope']['name'] == 'aegisops.harness', 'unexpected instrumentation scope')
                spans.extend(scope['spans'])
    return spans


def attributes(obj):
    out = {}
    for item in obj.get('attributes', []):
        key, value = item['key'], item['value']
        require(key not in out, 'duplicate attribute')
        require(len(value) == 1, 'unexpected attribute encoding')
        kind, content = next(iter(value.items()))
        require(kind in ('stringValue', 'intValue', 'boolValue'), 'unexpected attribute value type')
        out[key] = int(content) if kind == 'intValue' else content
    return out


def validate(file, probe_id, good_id, bad_id):
    spans = read_spans(file)
    require(len(spans) == 6, 'expected exactly six spans (disabled, unsampled and offline send none)')
    ids = set()
    for span in spans:
        require(re.fullmatch('[0-9a-f]{32}', span['traceId']), 'invalid trace ID')
        require(re.fullmatch('[0-9a-f]{16}', span['spanId']), 'invalid span ID')
        require(span['spanId'] not in ids and int(span['spanId'], 16), 'duplicate or zero span ID')
        ids.add(span['spanId'])
        require(int(span['endTimeUnixNano']) >= int(span['startTimeUnixNano']), 'invalid span duration')
        require(int(span['kind']) == 1, 'unexpected span kind')
        require(not span.get('events') and not span.get('links'), 'unexpected span content')
        require(not span.get('status', {}).get('message'), 'unexpected status message')

    probe_spans = [s for s in spans if s['traceId'] == probe_id]
    require(len(probe_spans) == 1, 'synthetic smoke trace missing')
    smoke = probe_spans[0]
    require(smoke['name'] == 'aegisops.telemetry.probe' and not smoke.get('parentSpanId'),
            'incorrect probe root')
    require(attributes(smoke) == {'aegisops.exit_code': 0}, 'unexpected probe attributes')
    require(int(smoke['status']['code']) == 1, 'probe did not succeed')

    for trace_id, runtime, failed in ((good_id, 'claude', False), (bad_id, 'codex', True)):
        group = [s for s in spans if s['traceId'] == trace_id]
        by_name = {s['name']: s for s in group}
        expected = {'aegisops.aidlc.ci', 'aegisops.verify.pinned'}
        if not failed:
            expected.add('aegisops.verify.slow')
        require(len(group) == len(expected) and set(by_name) == expected, 'incorrect tier execution')
        root = by_name['aegisops.aidlc.ci']
        require(root.get('parentSpanId') == PARENT, 'upstream parent not propagated')
        require(attributes(root) == {'aegisops.runtime': runtime, 'aegisops.command': 'ci',
                                     'aegisops.exit_code': int(failed)}, 'unexpected root attributes')
        require(int(root['status']['code']) == (2 if failed else 1), 'root status mismatch')
        for name in expected - {'aegisops.aidlc.ci'}:
            span = by_name[name]
            tier = name.rsplit('.', 1)[1]
            require(span.get('parentSpanId') == root['spanId'], 'child parent mismatch')
            require(attributes(span) == {'aegisops.verification.tier': tier,
                                         'aegisops.exit_code': int(failed),
                                         'aegisops.junit.cases': 1,
                                         'aegisops.junit.passed': int(not failed),
                                         'aegisops.junit.failed': int(failed),
                                         'aegisops.junit.unreadable': False}, 'unexpected JUnit attributes')
            require(int(span['status']['code']) == (2 if failed else 1), 'tier status mismatch')
            require(int(root['startTimeUnixNano']) <= int(span['startTimeUnixNano'])
                    <= int(span['endTimeUnixNano']) <= int(root['endTimeUnixNano']),
                    'child not contained in root time range')
    return len(spans)


def exercise(collector, evidence):
    evidence.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='aegisops-otel-e2e-') as directory:
        work = pathlib.Path(directory)
        env = fixture_environment(work)
        repo = make_fixture(work, env)
        version = run([collector, '--version'], env, work)
        require(version.returncode == 0, 'Collector version command failed')
        port = local_port()
        file = evidence / 'spans.jsonl'
        config = work / 'collector.yaml'
        config.write_text('receivers:\n  otlp:\n    protocols:\n      http:\n'
                          + f'        endpoint: 127.0.0.1:{port}\n'
                          + 'exporters:\n  file:\n'
                          + '    path: ' + json.dumps(str(file)) + '\n'
                          + '    format: json\n    flush_interval: 100ms\n'
                          + 'service:\n  pipelines:\n    traces:\n'
                          + '      receivers: [otlp]\n      exporters: [file]\n',
                          encoding='utf-8')
        env.update(AEGISOPS_TELEMETRY='1',
                   OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=f'http://127.0.0.1:{port}/v1/traces')
        good_id, bad_id = secrets.token_hex(16), secrets.token_hex(16)
        good = dict(env, AEGISOPS_RUNTIME='claude',
                    AEGISOPS_TRACEPARENT=f'00-{good_id}-{PARENT}-01')
        bad = dict(env, AEGISOPS_RUNTIME='codex', OTEL_E2E_FAIL='1',
                   AEGISOPS_TRACEPARENT=f'00-{bad_id}-{PARENT}-01')
        with (evidence / 'collector.log').open('w', encoding='utf-8') as log:
            process = subprocess.Popen([collector, '--config', str(config)], cwd=work, env=env,
                                       stdout=log, stderr=subprocess.STDOUT)
            try:
                wait_ready(process, port)
                accepted = probe(env, repo, 0)
                require(not accepted['partial_success'], 'unexpected partial success')
                baseline_good = cli(repo, dict(good, AEGISOPS_TELEMETRY='0'), 0)
                baseline_bad = cli(repo, dict(bad, AEGISOPS_TELEMETRY='0'), 1)
                require(cli(repo, good, 0) == baseline_good, 'live telemetry changed a passing gate')
                require(cli(repo, bad, 1) == baseline_bad, 'live telemetry changed a failed gate')
                unsampled = dict(good, AEGISOPS_TRACEPARENT=f'00-{secrets.token_hex(16)}-{PARENT}-00')
                require(cli(repo, unsampled, 0) == baseline_good, 'unsampled execution changed output')
                require(process.poll() is None, 'Collector stopped unexpectedly')
            finally:
                stop(process)

        # File exporter flushes on shutdown: inspect the actual Collector output, not the sender payload.
        count = validate(file, accepted['trace_id'], good_id, bad_id)
        probe(env, repo, 1)
        require(cli(repo, good, 0) == baseline_good, 'outage changed a passing gate')
        require(cli(repo, bad, 1) == baseline_bad, 'outage changed a failed gate')
        result = {'passed': True, 'collector_version': version.stdout.strip() or version.stderr.strip(),
                  'spans': count, 'trace_ids': {'probe': accepted['trace_id'], 'pass': good_id, 'fail': bad_id},
                  'checks': ['OTLP receiver acknowledgement', 'Collector file export', 'trace hierarchy',
                             'fast/slow verification and JUnit results', 'failed gate and slow-tier skip',
                             'disabled and unsampled no export', 'privacy allowlist',
                             'unchanged CLI JSON and exit codes during live export and outage',
                             'probe fails on outage'],
                  'native_runtime_verified': False}
        (evidence / 'evidence.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collector', default='otelcol-contrib', help='path to installed Collector binary')
    parser.add_argument('--evidence-dir', required=True, type=pathlib.Path, help='new directory for synthetic evidence')
    args = parser.parse_args()
    collector = shutil.which(args.collector)
    if not collector:
        parser.error('Collector binary not found; install otelcol-contrib first')
    exercise(str(pathlib.Path(collector).resolve()), args.evidence_dir.resolve())


if __name__ == '__main__':
    main()
