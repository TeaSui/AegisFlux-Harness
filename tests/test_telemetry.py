"""Privacy, wire shape, CLI and verification invariants for optional traces."""
import contextlib
import io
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
            telemetry._send(ENV['OTEL_EXPORTER_OTLP_TRACES_ENDPOINT'], {'resourceSpans': []})
            request = build.return_value.open.call_args.args[0]
            self.assertEqual(request.get_method(), 'POST')
            self.assertEqual(request.get_header('Content-type'), 'application/json')
            self.assertEqual(json.loads(request.data), {'resourceSpans': []})
            self.assertEqual(build.call_args.args[0].proxies, {})
            self.assertIsNone(build.call_args.args[1].redirect_request(None, None, 302, None, None, 'http://other'))
