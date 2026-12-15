"""Native distribution, privacy and runtime event contracts."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / 'plugins/aegisops-harness'
sys.path.insert(0, str(PLUGIN / 'scripts'))
from aidlc_lib import telemetry


class NativeTests(unittest.TestCase):
    def test_nat_1_distribution(self):
        with tempfile.TemporaryDirectory() as home:
            target = Path(home) / 'catalog'
            cmd = [sys.executable, str(ROOT / 'tools/package-codex.py'), str(target)]
            build = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            marketplace = json.loads((target / '.agents/plugins/marketplace.json').read_text())
            plugin = target / marketplace['plugins'][0]['source']['path']
            self.assertFalse((plugin / 'plugin.json').exists())
            self.assertTrue((PLUGIN / 'plugin.json').exists())
            manifest = json.loads((plugin / '.codex-plugin/plugin.json').read_text())
            self.assertEqual(len(list((plugin / manifest['skills']).glob('*/SKILL.md'))), 12)
            self.assertIn('AEGISOPS_HARNESS_PLUGIN_ROOT',
                          (plugin / manifest['skills'] / 'aidlc/SKILL.md').read_text())
            self.assertEqual((plugin / manifest['hooks']).read_bytes(), (PLUGIN / 'hooks/codex-hooks.json').read_bytes())
            self.assertTrue((plugin / 'scripts/aidlc_lib/telemetry.py').is_file())
            self.assertFalse(list(plugin.rglob('*.pyc')))
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)

    def capture(self, runtime, events, **settings):
        stream = io.BytesIO(b''.join((event if isinstance(event, bytes) else json.dumps(event).encode()) + b'\n'
                                    for event in events))
        env = dict(AEGISOPS_TELEMETRY='1', OTEL_EXPORTER_OTLP_TRACES_ENDPOINT='http://127.0.0.1:4318/v1/traces')
        env.update(settings)
        self.assertTrue((PLUGIN / 'scripts/aidlc_lib/native.py').is_file(), 'native observer missing')
        from aidlc_lib import native
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(telemetry, '_export') as send:
            native.observe(runtime, stream)
            self.assertEqual(stream.read(), b'')
            if not send.called:
                return []
            self.assertEqual(send.call_count, 1)
            payload = send.call_args.args[1]
            self.assertNotIn('private', json.dumps(payload))
            return payload['resourceSpans'][0]['scopeSpans'][0]['spans']

    def test_nat_2_events(self):
        start = {'type': 'system', 'subtype': 'init', 'session_id': 'private'}
        tool = {'type': 'tool_use', 'id': 'private', 'name': 'Bash', 'input': {'command': 'private'}}
        result = {'type': 'tool_result', 'tool_use_id': 'private', 'content': 'private', 'is_error': True}
        root, child = self.capture('claude', [start, {'type': 'assistant', 'message': {'content': [tool]}},
            {'type': 'user', 'message': {'content': [result]}}, {'type': 'result', 'is_error': False}])
        self.assertEqual(child['status'], {'code': 2})
        self.assertEqual(child['parentSpanId'], root['spanId'])
        item = {'id': 'private', 'type': 'command_execution', 'command': 'private'}
        root, child = self.capture('codex', [{'type': 'turn.started'}, {'type': 'item.started', 'item': item},
            {'type': 'item.completed', 'item': dict(item, exit_code=0)}, {'type': 'turn.completed'}])
        self.assertEqual(child['status'], {'code': 1})
        self.assertEqual(child['parentSpanId'], root['spanId'])
        self.assertEqual(child['traceId'], root['traceId'])
        self.assertEqual([root['name'], child['name']], ['aegisops.agent', 'aegisops.tool'])
        self.assertLessEqual(int(root['startTimeUnixNano']), int(child['startTimeUnixNano']))
        self.assertLessEqual(int(child['endTimeUnixNano']), int(root['endTimeUnixNano']))
        self.assertEqual(self.capture('codex', [{'type': 'turn.started'}, {'type': 'turn.failed'}])[0]
                         ['status']['code'], 2)

    def test_nat_session_propagation(self):
        session = 'c' * 32
        item = {'id': 'private', 'type': 'command_execution', 'command': 'private'}
        claude = [
            {'type': 'system', 'subtype': 'init', 'session_id': 'private'},
            {'type': 'assistant', 'message': {'content': [
                {'type': 'tool_use', 'id': 'private', 'name': 'Bash'}]}},
            {'type': 'user', 'message': {'content': [
                {'type': 'tool_result', 'tool_use_id': 'private'}]}},
            {'type': 'result', 'session_id': 'private', 'is_error': False},
        ]
        codex = [
            {'type': 'thread.started', 'thread_id': 'private'},
            {'type': 'turn.started'}, {'type': 'item.started', 'item': item},
            {'type': 'item.completed', 'item': dict(item, exit_code=0)},
            {'type': 'turn.completed'},
        ]
        for runtime, events in (('claude', claude), ('codex', codex)):
            with self.subTest(runtime=runtime):
                spans = self.capture(runtime, events, AEGISOPS_SESSION_ID=session)
                self.assertEqual(len(spans), 2)
                for span in spans:
                    self.assertIn({'key': 'session.id', 'value': {'stringValue': session}},
                                  span['attributes'])
                for span in self.capture(runtime, events):
                    self.assertNotIn('session.id', [a['key'] for a in span['attributes']])

    def test_nat_5_privacy(self):
        start, end = {'type': 'turn.started'}, {'type': 'turn.completed'}
        for env in ({'AEGISOPS_TELEMETRY': '0'},
                    {'AEGISOPS_TRACEPARENT': '00-' + '1'*32 + '-' + '2'*16 + '-00'}):
            self.assertEqual(self.capture('codex', [start, end], **env), [])
        for bad in (b'not json', b'{"type":"turn.started","type":"unknown"}',
                    b' ' * 270000 + b'{}', start, {'type': 'thread.started'}):
            with self.subTest(kind=type(bad).__name__):
                self.assertEqual(self.capture('codex', [start, bad, end]), [])
        self.assertEqual(self.capture('claude', [
            {'type': 'system', 'subtype': 'init', 'session_id': 'one'},
            {'type': 'result', 'session_id': 'two', 'is_error': False}]), [])
        self.assertEqual(self.capture('codex', [start, end, end]), [])
        self.assertEqual(self.capture('codex', [start]), [])
        self.assertEqual(self.capture('other', [start, end]), [])
        events = [start]
        for i in range(180):
            item = {'type': 'command_execution', 'id': str(i), 'exit_code': 0}
            events += [{'type': name, 'item': item} for name in ('item.started','item.completed')]
        self.assertEqual(len(self.capture('codex', events + [end])), 128)
        self.assertEqual(len(self.capture('codex', [start, end])), 1)

    def usage(self, runtime, counters, **env):
        if runtime == 'claude':
            events = [{'type': 'system', 'subtype': 'init'}, {'type': 'result', 'usage': counters,
                       'is_error': False, 'total_cost_usd': env.pop('cost', None)}]
        else:
            events = [{'type': 'turn.started'}, {'type': 'turn.completed', 'usage': counters}]
        root, = self.capture(runtime, events, **env)
        return {a['key']: next(iter(a['value'].values())) for a in root['attributes']}

    def test_nat_3_usage(self):
        usage = dict(input_tokens=60, output_tokens=5, cached_input_tokens=12, reasoning_output_tokens=2)
        attrs = self.usage('codex', usage)
        self.assertEqual(attrs.get('gen_ai.usage.input_tokens'), '60')
        self.assertEqual(attrs['gen_ai.usage.output_tokens'], '5')
        self.assertEqual(attrs['gen_ai.usage.cache_read.input_tokens'], '12')
        self.assertEqual(attrs['gen_ai.usage.reasoning.output_tokens'], '2')
        attrs = self.usage('claude', dict(input_tokens=5, output_tokens=9, cache_read_input_tokens=4,
                                          cache_creation_input_tokens=7))
        self.assertEqual(attrs['gen_ai.usage.input_tokens'], '16')
        self.assertEqual(attrs['gen_ai.usage.cache_write.input_tokens'], '7')
        for bad in (-1, True, 'private', 2**63, 1.5):
            self.assertNotIn('gen_ai.usage.input_tokens', self.usage('codex', dict(usage, input_tokens=bad)))
        self.assertNotIn('gen_ai.usage.output_tokens', self.usage('codex', dict(usage, cached_input_tokens=61)))
        self.assertNotIn('gen_ai.usage.output_tokens', self.usage('codex', dict(usage, reasoning_output_tokens=6)))

    def test_nat_4_cost(self):
        usage = dict(input_tokens=100, output_tokens=10, cached_input_tokens=20, reasoning_output_tokens=6)
        key = 'aegisops.cost.usd'
        rates = dict(AEGISOPS_USD_PER_MILLION='{"input":2,"output":10,"read":0.5,"write":5}')
        self.assertNotIn(key, self.usage('codex', usage))
        attrs = self.usage('codex', usage, **rates)
        self.assertEqual(attrs.get(key), 0.00027)
        self.assertEqual(attrs['aegisops.cost.source'], 'rate_card')
        claude = dict(input_tokens=10, output_tokens=10, cache_read_input_tokens=2, cache_creation_input_tokens=5)
        self.assertEqual(self.usage('claude', claude, **rates)[key], 0.000146)
        for cost in (0, 0.5):
            attrs = self.usage('claude', claude, cost=cost, **rates)
            self.assertEqual(attrs[key], cost)
            self.assertEqual(attrs['aegisops.cost.source'], 'runtime')
        for invalid in ('{"input":2,"output":10}', '{"input":1e1000000000,"output":1,"read":1}',
                        '{"input":true,"read":1,"output":10}', '{"read":1,"output":-1,"input":10}'):
            self.assertNotIn(key, self.usage('codex', usage, AEGISOPS_USD_PER_MILLION=invalid))
        for value in (-1, True, '0.1'):
            self.assertNotIn(key, self.usage('claude', claude, cost=value))

    def test_nat_2_mismatched_completion(self):
        tool = {'type': 'command_execution', 'id': 'private'}
        for invalid in (dict(tool,type='file_change',status='completed'),
                        dict(tool,status='failed',exit_code=0), dict(tool,exit_code=False,status='completed')):
            events = [{'type':'turn.started'}, {'type':'item.started','item':tool},
                      {'type':'item.completed','item':invalid}, {'type':'turn.completed'}]
            self.assertFalse(any(span['name']=='aegisops.tool' and span['status']['code']==1
                                 for span in self.capture('codex',events)))
