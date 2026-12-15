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
