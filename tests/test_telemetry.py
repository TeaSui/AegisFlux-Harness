"""Privacy, wire shape, CLI and verification invariants for optional traces."""
import contextlib
import concurrent.futures
import io
import http.server
import threading
import time
import subprocess
import tempfile
import json
import os
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'plugins' / 'aegisops-harness' / 'scripts'))
import aidlc
from aidlc_lib import telemetry

ENV = {'AEGISOPS_TELEMETRY': '1',
       'OTEL_EXPORTER_OTLP_TRACES_ENDPOINT': 'http://localhost:4318/v1/traces',
       'AEGISOPS_RUNTIME': 'codex'}


def spans(export):
    return export.call_args.args[1]['resourceSpans'][0]['scopeSpans'][0]['spans']


def attrs(span):
    return {item['key']: next(iter(item['value'].values())) for item in span['attributes']}


class TelemetryTests(unittest.TestCase):
    def test_otl_1_ambiguous_urls_never_start_a_trace(self):
        for url in ('https://collector..example/path', 'https://-a.example/path', 'https://a-.example/path',
                    'https://collector/v1/traces%ZZ', 'https://host/%0', 'https://host/bad|path',
                    'https://' + 'a' * 64 + '.test/path', 'https://' + 'aaaa.' * 51 + 'test/path',
                    'http://127.1/v1/traces', 'http://0177.0.0.1/v1/traces', 'http://0x7f000001/traces',
                    'http://localhost:/v1/traces', 'http://localhost:0/v1/traces',
                    'http://%6cocalhost/v1/traces', 'https://[::1]suffix/traces',
                    'https://example.org\\host/traces', 'https://host/traces?',
                    'https://host/traces#', 'https://host/\x7f'):
            env = dict(ENV, OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=url)
            with self.subTest(url=url), mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(telemetry, '_export') as export:
                with telemetry.command('status') as span:
                    self.assertIsNone(span)
                export.assert_not_called()

    def test_otl_1_valid_authorities_survive_validation(self):
        for url in ('https://col-1.example./v1/%74races', 'http://[::1]:4318/v1/traces', 'https://collector.example.com/v1/traces',
                    'http://collector:4318/v1/traces'):
            env = dict(ENV, OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=url)
            with self.subTest(url=url), mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(telemetry, '_export') as export:
                with telemetry.command('status') as span:
                    self.assertIsNotNone(span)
                self.assertEqual(export.call_args.args[0], url)

    def test_otl_1_disabled_and_invalid_destination(self):
        for env in ({}, {'OTEL_EXPORTER_OTLP_TRACES_ENDPOINT': ENV['OTEL_EXPORTER_OTLP_TRACES_ENDPOINT']},
                    dict(ENV, OTEL_EXPORTER_OTLP_TRACES_ENDPOINT='file:///tmp/trace'),
                    dict(ENV, OTEL_EXPORTER_OTLP_TRACES_ENDPOINT='https://user:password@host/v1/traces'),
                    dict(ENV, OTEL_EXPORTER_OTLP_TRACES_ENDPOINT='http://host:99999/v1/traces')):
            with self.subTest(env=env), mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(telemetry, '_export') as export:
                with telemetry.command('verify') as span:
                    self.assertIsNone(span)
                export.assert_not_called()

    def test_otl_2_command_and_verification_wire_shape(self):
        @telemetry.verification_tier
        def tier(spec, config, chosen, timeout):
            return [('FAIL', 'private finding')], 0, 'private output', {'cases': 3, 'passed': 2, 'failed': 1}
        config = {}
        with mock.patch.dict(os.environ, ENV, clear=True), mock.patch.object(telemetry, '_export') as export:
            with telemetry.command('verify') as root:
                result = tier(None, config, config, 10)
                self.assertEqual(result[2], 'private output')
                root.result(1)
            root, child = spans(export)
        self.assertRegex(root['traceId'], r'^[0-9a-f]{32}$')
        self.assertRegex(root['spanId'], r'^[0-9a-f]{16}$')
        self.assertEqual(child['traceId'], root['traceId'])
        self.assertEqual(child['parentSpanId'], root['spanId'])
        self.assertEqual(root['status']['code'], 2)
        self.assertEqual(child['status']['code'], 2)
        self.assertEqual(attrs(child)['aegisops.junit.failed'], '1')
        self.assertEqual(attrs(root)['aegisops.runtime'], 'codex')
        self.assertGreaterEqual(int(root['endTimeUnixNano']), int(root['startTimeUnixNano']))
        self.assertNotIn('private', json.dumps(export.call_args.args[1]))

    def test_otl_2_tier_allowlist_preserves_private_results_locally(self):
        result = ([('OK', 'private finding')], 0, 'private output',
                  {'cases': 2, 'passed': 2, 'failed': 0, 'unreadable': False,
                   'req_pass': {'private requirement'}, 'private field': 42})

        @telemetry.verification_tier
        def run(spec, config, tier, timeout):
            return result

        env = dict(ENV, AEGISOPS_RUNTIME='private runtime')
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(telemetry, '_export') as export:
            config = {}
            with telemetry.command('ci') as root:
                for tier in (config, {}):
                    self.assertIs(run(None, config, tier, 10), result)
                root.result(0)
            root, fast, slow = spans(export)
            self.assertEqual(attrs(root), {'aegisops.runtime': 'unknown', 'aegisops.command': 'ci',
                                           'aegisops.exit_code': '0'})
            for child, label in ((fast, 'pinned'), (slow, 'slow')):
                self.assertEqual(attrs(child), {'aegisops.verification.tier': label,
                                                'aegisops.exit_code': '0', 'aegisops.junit.cases': '2',
                                                'aegisops.junit.passed': '2', 'aegisops.junit.failed': '0',
                                                'aegisops.junit.unreadable': False})
            self.assertNotIn('private', json.dumps(export.call_args.args[1]))

    def test_otl_10_session_groups_independent_traces_and_all_spans(self):
        session = 'a' * 32
        config = {}

        @telemetry.verification_tier
        def tier(spec, config, chosen, timeout):
            return [], 0, '', {}

        traces = []
        with mock.patch.dict(os.environ, dict(ENV, AEGISOPS_SESSION_ID=session), clear=True), \
                mock.patch.object(telemetry, '_export') as export:
            for _ in range(2):
                with telemetry.command('verify') as root:
                    # A changed environment must not split an in-flight trace.
                    with mock.patch.dict(os.environ, {'AEGISOPS_SESSION_ID': 'b' * 32}):
                        tier(None, config, config, 10)
                    root.result(0)
                traces.append(spans(export))
        self.assertNotEqual(traces[0][0]['traceId'], traces[1][0]['traceId'])
        for root, child in traces:
            self.assertEqual(root['traceId'], child['traceId'])
            self.assertEqual(child['parentSpanId'], root['spanId'])
            for span in (root, child):
                self.assertEqual(attrs(span)['session.id'], session)
                self.assertEqual(sum(a['key'] == 'session.id' for a in span['attributes']), 1)

    def test_otl_10_missing_or_invalid_session_is_omitted(self):
        for session in (None, '', 'private session', '0' * 32, 'A' * 32,
                        'a' * 31, 'a' * 33, 'a' * 32 + '\n'):
            env = dict(ENV)
            if session is not None:
                env['AEGISOPS_SESSION_ID'] = session
            with self.subTest(session=session), mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(telemetry, '_export') as export:
                with telemetry.command('status') as root:
                    root.result(0)
                self.assertNotIn('session.id', attrs(spans(export)[0]))
        with mock.patch.dict(os.environ, dict(ENV, AEGISOPS_SESSION_ID='a' * 32,
                                             AEGISOPS_TELEMETRY='0'), clear=True), \
                mock.patch.object(telemetry, '_export') as export:
            with telemetry.command('status') as root:
                self.assertIsNone(root)
            export.assert_not_called()

    def test_otl_3_cli_output_and_exit_unchanged(self):
        for code in (0, 1, 2):
            def execute(args):
                return code, {'secret': 'do not export'}, ['original output']
            with mock.patch.dict(os.environ, ENV, clear=True), \
                    mock.patch.object(aidlc, 'cmd_status', execute), \
                    mock.patch.object(telemetry, '_export') as export, contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(aidlc.main(['status', '--json']), code)
                self.assertEqual(json.loads(out.getvalue()), {'command': 'status', 'exit': code, 'secret': 'do not export'})
                root = spans(export)[0]
                self.assertEqual(attrs(root)['aegisops.exit_code'], str(code))
                self.assertNotIn('do not export', json.dumps(root))

    def test_otl_4_transport_failure_isolated(self):
        with mock.patch.dict(os.environ, ENV, clear=True), \
                mock.patch.object(telemetry, '_send', side_effect=OSError('offline')) as send, \
                mock.patch.object(aidlc, 'cmd_status', return_value=(1, {}, ['unchanged'])), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(aidlc.main(['status', '--json']), 1)
            self.assertEqual(json.loads(out.getvalue())['exit'], 1)
            send.assert_called_once()

    def test_otl_4_probe_has_a_caller_deadline(self):
        release = threading.Event()

        def stall(endpoint, payload):
            release.wait(2)
            return {}

        with mock.patch.dict(os.environ, ENV, clear=True), \
                mock.patch.object(telemetry, '_TIMEOUT', 0.05), \
                mock.patch.object(telemetry, '_send', side_effect=stall):
            try:
                start = time.monotonic()
                with self.assertRaises(TimeoutError):
                    telemetry.probe()
                self.assertLess(time.monotonic() - start, 1)
            finally:
                release.set()

    def test_otl_4_worker_limit_applies_after_timeout(self):
        release = threading.Event()
        workers = []

        def stall(endpoint, payload):
            workers.append(threading.current_thread())
            release.wait(3)
            return {}

        with mock.patch.dict(os.environ, ENV, clear=True), \
                mock.patch.object(telemetry, '_TIMEOUT', 0.03), \
                mock.patch.object(telemetry, '_send', side_effect=stall):
            try:
                for _ in range(8):
                    with telemetry.command('verify') as root:
                        root.result(1)
                self.assertGreater(len(workers), 0)
                self.assertLessEqual(len(workers), 4)
                with self.assertRaises(TimeoutError):
                    telemetry.probe()
                self.assertLessEqual(len(workers), 4)
            finally:
                release.set()
                for worker in workers:
                    worker.join(2)
        with mock.patch.dict(os.environ, ENV, clear=True), \
                mock.patch.object(telemetry, '_send', return_value={}):
            self.assertFalse(telemetry.probe()['partial_success'])

    def test_otl_4_concurrent_tiers_belong_to_their_own_commands(self):
        barrier = threading.Barrier(2, timeout=5)

        @telemetry.verification_tier
        def tier(spec, config, chosen, timeout):
            barrier.wait()
            return [], 0, '', None

        def invoke(command):
            config = {}
            with telemetry.command(command) as root:
                tier(None, config, config, 10)
                root.result(0)

        with mock.patch.dict(os.environ, ENV, clear=True), \
                mock.patch.object(telemetry, '_export') as export, \
                concurrent.futures.ThreadPoolExecutor(2) as pool:
            list(pool.map(invoke, ('ci', 'verify')))
        self.assertEqual(export.call_count, 2)
        ids = set()
        for call in export.call_args_list:
            root, child = call.args[1]['resourceSpans'][0]['scopeSpans'][0]['spans']
            self.assertEqual(child['traceId'], root['traceId'])
            self.assertEqual(child['parentSpanId'], root['spanId'])
            ids.add(root['traceId'])
        self.assertEqual(len(ids), 2)

    def test_otl_5_parent_context_and_sampling(self):
        trace_id, span_id = '1' * 32, '2' * 16
        for flags in ('00', '01'):
            env = dict(ENV, AEGISOPS_TRACEPARENT='00-' + trace_id + '-' + span_id + '-' + flags)
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(telemetry, '_export') as export:
                with telemetry.command('check') as root:
                    if root:
                        root.result(0)
                if flags == '00':
                    export.assert_not_called()
                else:
                    root = spans(export)[0]
                    self.assertEqual(root['traceId'], trace_id)
                    self.assertEqual(root['parentSpanId'], span_id)

    def test_otl_5_nested_disabled_scopes_mask_then_restore_outer_context(self):
        @telemetry.verification_tier
        def tier(spec, config, chosen, timeout):
            return [], 0, '', None

        config = {}
        unsampled = '00-' + '1' * 32 + '-' + '2' * 16 + '-00'
        with mock.patch.dict(os.environ, ENV, clear=True), mock.patch.object(telemetry, '_export') as export:
            with telemetry.command('ci'):
                for change in ({'AEGISOPS_TELEMETRY': '0'}, {'AEGISOPS_TRACEPARENT': unsampled}):
                    with mock.patch.dict(os.environ, change), telemetry.command('verify') as nested:
                        self.assertIsNone(nested)
                        self.assertEqual(tier(None, config, {}, 1)[1], 0)
                tier(None, config, config, 1)
        self.assertEqual(export.call_count, 1)
        self.assertEqual([s['name'] for s in spans(export)], ['aegisops.aidlc.ci', 'aegisops.verify.pinned'])

    def test_otl_5_probe_respects_parent_sampling(self):
        prefix = '00-' + '1' * 32 + '-' + '2' * 16 + '-'
        with mock.patch.dict(os.environ, ENV, clear=True), mock.patch.object(telemetry, '_export', return_value={}) as send:
            os.environ['AEGISOPS_TRACEPARENT'] = prefix + '00'
            with self.assertRaises(ValueError):
                telemetry.probe()
            send.assert_not_called()
            os.environ['AEGISOPS_TRACEPARENT'] = prefix + '01'
            self.assertEqual(telemetry.probe()['trace_id'], '1' * 32)
            self.assertEqual(spans(send)[0]['parentSpanId'], '2' * 16)

    def test_otl_6_slow_tier_and_span_limit(self):
        calls = []
        @telemetry.verification_tier
        def tier(spec, config, chosen, timeout):
            calls.append(chosen)
            return [], 0, '', None
        with mock.patch.dict(os.environ, ENV, clear=True), mock.patch.object(telemetry, '_export') as export:
            with telemetry.command('ci') as root:
                config, slow = {}, {}
                for _ in range(telemetry._MAX_SPANS + 2):
                    tier(None, config, slow, 1)
                root.result(0)
            self.assertEqual(len(calls), telemetry._MAX_SPANS + 2)
            self.assertEqual(len(spans(export)), telemetry._MAX_SPANS)
            self.assertEqual(spans(export)[1]['name'], 'aegisops.verify.slow')

    def test_otl_7_http_post_json_without_redirect_or_proxy(self):
        with mock.patch.object(telemetry.urllib.request, 'build_opener') as build:
            response = build.return_value.open.return_value.__enter__.return_value
            response.status = 200
            response.headers.get_content_type.return_value = 'application/json'
            response.headers.get_all.return_value = ['application/json']
            response.read.return_value = b'{}'
            telemetry._send(ENV['OTEL_EXPORTER_OTLP_TRACES_ENDPOINT'], {'resourceSpans': []})
            request = build.return_value.open.call_args.args[0]
            self.assertEqual(request.get_method(), 'POST')
            self.assertEqual(request.get_header('Content-type'), 'application/json')
            self.assertEqual(json.loads(request.data), {'resourceSpans': []})
            self.assertEqual(build.call_args.args[0].proxies, {})
            self.assertIsNone(build.call_args.args[1].redirect_request(None, None, 302, None, None, 'http://other'))


    def test_otl_4_instrumentation_errors_cannot_change_cli_or_tier(self):
        for method in ('_parent', '_Span', '_export'):
            with self.subTest(method=method), mock.patch.dict(os.environ, ENV, clear=True), \
                    mock.patch.object(telemetry, method, side_effect=RuntimeError('internal telemetry fault')), \
                    mock.patch.object(aidlc, 'cmd_status', return_value=(1, {}, ['unchanged'])) as actual, \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(aidlc.main(['status', '--json']), 1)
                self.assertEqual(json.loads(out.getvalue())['exit'], 1)
                actual.assert_called_once()

        @telemetry.verification_tier
        def tier(spec, config, chosen, timeout):
            return [], 1, 'unchanged', None
        config = {}
        with mock.patch.dict(os.environ, ENV, clear=True), mock.patch.object(telemetry, '_export'), \
                telemetry.command('verify'):
            with mock.patch.object(telemetry, '_Span', side_effect=RuntimeError('child fault')):
                self.assertEqual(tier(None, config, config, 1), ([], 1, 'unchanged', None))

    def test_otl_4_business_exception_is_not_swallowed(self):
        @telemetry.verification_tier
        def tier(spec, config, chosen, timeout):
            raise ValueError('original error')
        config = {}
        with mock.patch.dict(os.environ, ENV, clear=True), mock.patch.object(telemetry, '_export'):
            with self.assertRaisesRegex(ValueError, 'original error'):
                with telemetry.command('verify'):
                    tier(None, config, config, 1)


    def test_otl_7_incomplete_http_body_never_confirms_acceptance(self):
        import http.client
        for headers in (b'Content-Type: text/html', b'Content-Type: application/json', b'Content-Length: 12', b'Content-Length: 70000',
                        b'Content-Length: 2\r\nContent-Length: 5'):
            with mock.patch.dict(os.environ, ENV, clear=True), \
                    mock.patch.object(telemetry.urllib.request, 'build_opener') as build:
                sock = mock.Mock()
                sock.makefile.return_value = io.BytesIO(
                    b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n' + headers + b'\r\n\r\n{}')
                raw = http.client.HTTPResponse(sock)
                raw.begin()
                self.addCleanup(raw.close)
                build.return_value.open.return_value.__enter__.return_value = raw
                with self.assertRaises(ValueError):
                    telemetry.probe()

    def test_otl_7_receiver_response_contract(self):
        cases = [
            (200, 'application/json', b'{}', True),
            (200, 'application/json', b'{"partialSuccess":{}}', True),
            (200, 'application/json', b'{"partialSuccess":{"rejectedSpans":"0","errorMessage":""}}', True),
            (200, 'application/json', b'{"partialSuccess":{"errorMessage":42}}', False),
            (200, 'application/json', b'{"partialSuccess":{"rejectedSpans":"0","errorMessage":"warning"}}', True),
            (200, 'application/json', b'{"partialSuccess":{"rejectedSpans":"1"}}', False),
            (200, 'application/json', b'[]', False),
            (200, 'text/html', b'{}', False),
            (204, 'application/json', b'{}', False),
            (200, 'application/json', b'{}'.ljust(65536), True),
            (200, 'application/json', b'{}'.ljust(65537), False),
        ]
        for code, content_type, body, expected in cases:
            with self.subTest(code=code, content_type=content_type, size=len(body)), \
                    mock.patch.object(telemetry.urllib.request, 'build_opener') as build:
                response = build.return_value.open.return_value.__enter__.return_value
                response.status = code
                response.headers.get_content_type.return_value = content_type
                response.headers.get_all.return_value = [content_type]
                response.read.return_value = body
                if expected:
                    self.assertIsInstance(telemetry._send(ENV['OTEL_EXPORTER_OTLP_TRACES_ENDPOINT'], {}), dict)
                else:
                    with self.assertRaises(ValueError):
                        telemetry._send(ENV['OTEL_EXPORTER_OTLP_TRACES_ENDPOINT'], {})

    def test_otl_7_probe_rejects_ambiguous_acceptance(self):
        for body in (b'{"partialSuccess":{"rejectedSpans":1,"rejectedSpans":0}}',
                     b'{"partialSuccess":{"rejectedSpans":1},"partialSuccess":{}}',
                     b'{"partialSuccess":{"rejectedSpans":"0_0"}}',
                     b'{"partialSuccess":{"rejectedSpans":" 0"}}',
                     b'{"partialSuccess":{"rejectedSpans":false}}',
                     b'{"invalid":NaN}', '{}'.encode('utf-16')):
            with self.subTest(body=body), mock.patch.dict(os.environ, ENV, clear=True), \
                    mock.patch.object(telemetry.urllib.request, 'build_opener') as build:
                response = build.return_value.open.return_value.__enter__.return_value
                response.status = 200
                response.headers.get_content_type.return_value = 'application/json'
                response.headers.get_all.return_value = ['application/json']
                response.read.return_value = body
                with self.assertRaises(ValueError):
                    telemetry.probe()

    def test_otl_7_probe_distinguishes_empty_partial_success_from_warning(self):
        for body, expected in [
            ({}, False),
            ({'partialSuccess': {}}, False),
            ({'partialSuccess': {'rejectedSpans': 0}}, False),
            ({'partialSuccess': {'rejectedSpans': '0', 'errorMessage': ''}}, False),
            ({'partialSuccess': {'rejectedSpans': '0', 'errorMessage': 'private warning'}}, True),
        ]:
            with self.subTest(body=body), mock.patch.dict(os.environ, ENV, clear=True), \
                    mock.patch.object(telemetry.urllib.request, 'build_opener') as build:
                response = build.return_value.open.return_value.__enter__.return_value
                response.status = 200
                response.headers.get_content_type.return_value = 'application/json'
                response.headers.get_all.return_value = ['application/json']
                response.read.return_value = json.dumps(body).encode('utf-8')
                result = telemetry.probe()
                self.assertIs(result['partial_success'], expected)
                self.assertNotIn('private warning', json.dumps(result))


class LoopbackReceiverTests(unittest.TestCase):
    """Real localhost HTTP socket; no external services, credentials or mocks of the CLI."""

    def setUp(self):
        self.received = []
        received = self.received

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers['Content-Length']))
                received.append((self.path, self.headers.get_content_type(), json.loads(body)))
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', '2')
                self.end_headers()
                self.wfile.write(b'{}')

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join, 3)
        self.addCleanup(self.server.shutdown)
        self.endpoint = 'http://127.0.0.1:%d/v1/traces' % self.server.server_port

    def test_otl_7_real_cli_http_and_opt_in(self):
        script = ROOT / 'plugins' / 'aegisops-harness' / 'scripts' / 'aidlc.py'
        with tempfile.TemporaryDirectory() as repo:
            env = dict(os.environ, AEGISOPS_TELEMETRY='0',
                       OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=self.endpoint, AEGISOPS_RUNTIME='claude')
            env.pop('AEGISOPS_TRACEPARENT', None)
            cmd = [sys.executable, str(script), 'status', '--repo', repo, '--json']
            disabled = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=20)
            self.assertEqual(disabled.returncode, 0, disabled.stderr)
            self.assertEqual(self.received, [])
            env['AEGISOPS_TELEMETRY'] = '1'
            enabled = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=20)
            self.assertEqual((enabled.returncode, enabled.stdout, enabled.stderr),
                             (disabled.returncode, disabled.stdout, disabled.stderr))
        self.assertEqual(len(self.received), 1)
        path, content_type, payload = self.received[0]
        self.assertEqual((path, content_type), ('/v1/traces', 'application/json'))
        root = payload['resourceSpans'][0]['scopeSpans'][0]['spans'][0]
        self.assertEqual(root['name'], 'aegisops.aidlc.status')
        self.assertEqual(attrs(root)['aegisops.runtime'], 'claude')

    def test_otl_7_probe_requires_receiver_ack(self):
        with mock.patch.dict(os.environ, dict(ENV, OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=self.endpoint), clear=True):
            result = telemetry.probe()
        self.assertFalse(result['partial_success'])
        root = self.received[0][2]['resourceSpans'][0]['scopeSpans'][0]['spans'][0]
        self.assertEqual(root['traceId'], result['trace_id'])
        self.assertEqual(root['name'], 'aegisops.telemetry.probe')

    def test_otl_3_missing_spec_error_matches_disabled_cli(self):
        script = ROOT / 'plugins' / 'aegisops-harness' / 'scripts' / 'aidlc.py'
        with tempfile.TemporaryDirectory() as repo:
            env = dict(os.environ, OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=self.endpoint)
            env.pop('AEGISOPS_TRACEPARENT', None)
            for options in ([], ['--json']):
                cmd = [sys.executable, str(script), 'check', 'private-missing', '--repo', repo] + options
                baseline, traced = [subprocess.run(cmd, env=dict(env, AEGISOPS_TELEMETRY=flag),
                                                   capture_output=True, timeout=20) for flag in ('0', '1')]
                self.assertEqual(baseline.returncode, 2)
                self.assertEqual((traced.returncode, traced.stdout, traced.stderr),
                                 (baseline.returncode, baseline.stdout, baseline.stderr))
        self.assertEqual(len(self.received), 2)
        self.assertNotIn('private-missing', json.dumps(self.received))
