#!/usr/bin/env python3
"""Optional CLI smoke test. Run the committed plugin with a temporary home and loopback model."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
KEY = 'loopback-fixture-only'
PROVIDER = 'https://api.deepseek.com/'
REPORT = """## Readiness
- criteria: pass — DEMO-1
- plan: pass — plan.md:1
- tasks: pass — T1
- security: n.a. — synthetic fixture
## Findings
No findings.
Verdict: READY"""


def messages(model, text):
    message = dict(type='message', id='msg_test', role='assistant', content=[], model=model,
                   stop_reason=None, stop_sequence=None, usage=dict(input_tokens=15, output_tokens=1))
    yield dict(type='message_start', message=message)
    yield dict(type='content_block_start', index=0, content_block=dict(type='text', text=''))
    yield dict(type='content_block_delta', index=0, delta=dict(type='text_delta', text=text))
    yield dict(type='content_block_stop', index=0)
    yield dict(type='message_delta', delta=dict(stop_reason='end_turn', stop_sequence=None), usage=dict(output_tokens=2))
    yield dict(type='message_stop')


def responses(text):
    item = dict(type='message', role='assistant', id='msg_1', content=[dict(type='output_text', text=text)])
    yield dict(type='response.created', response=dict(id='resp_1'))
    yield dict(type='response.output_item.done', output_index=0, item=item)
    yield dict(type='response.completed', response=dict(id='resp_1', output=[item]))


class Model(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        path = self.path.partition('?')[0]
        if path not in ('/anthropic/v1/messages', '/responses'):
            self.send_error(404)
            return
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        authenticated = self.headers.get('Authorization') == 'Bearer ' + KEY
        self.server.calls.append((path, body, authenticated))
        stream = responses(self.server.reply) if path == '/responses' else messages(body['model'], self.server.reply)
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.end_headers()
        for event in stream:
            self.wfile.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())


class DeepSeekCLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix='aegisops-cli-')
        cls.addClassCleanup(temp.cleanup)
        home = Path(temp.name)
        cls.repo = home / 'demo'
        catalog = home / 'catalog'
        cls.env = dict(PATH=os.environ['PATH'], HOME=str(home), CODEX_HOME=str(home / '.codex'),
                       NO_PROXY='localhost,127.0.0.1', CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1',
                       DEEPSEEK_API_KEY=KEY)
        (home / '.codex').mkdir()
        subprocess.run([sys.executable, ROOT / 'tools/package-codex.py', catalog], check=True)
        for command in (['git', 'init', '-q', cls.repo], ['codex', 'plugin', 'marketplace', 'add', catalog],
                        ['codex', 'plugin', 'add', 'aegisops-harness@aegisops-harness-local']):
            subprocess.run(command, cwd=home, env=cls.env, check=True, timeout=30)
        scripts = catalog / 'plugins/aegisops-harness/scripts'
        sys.path.insert(0, str(scripts))
        cls.addClassCleanup(sys.path.pop, 0)
        import deepseek
        cls.launcher = deepseek
        spec = importlib.util.spec_from_file_location('reviewer', scripts / 'codex-review.py')
        cls.reviewer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.reviewer)
        cls.server = HTTPServer(('127.0.0.1', 0), Model)
        cls.addClassCleanup(cls.server.server_close)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.shutdown)
        cls.url = f'http://127.0.0.1:{cls.server.server_port}/'

    def setUp(self):
        self.server.calls = []
        self.server.reply = 'fixture response'
        clean = patch.dict(os.environ, self.env, clear=True)
        clean.start()
        self.addCleanup(clean.stop)

    def local_codex(self, args):
        self.assertEqual(sum(f'base_url="{PROVIDER}"' in arg for arg in args), 1, 'unexpected Codex endpoint')
        return [arg.replace(PROVIDER, self.url) for arg in args]

    def launch(self, host, args, env):
        if host == 'codex':
            args = self.local_codex(args) + ['exec', '--strict-config', '--ephemeral', '--sandbox', 'read-only']
        else:
            self.assertEqual(host, 'claude')
            self.assertEqual(env['ANTHROPIC_BASE_URL'], PROVIDER + 'anthropic')
            env['ANTHROPIC_BASE_URL'] = self.url + 'anthropic'
            args.append('-p')
        result = subprocess.run([*args, 'hello'], env=env, cwd=self.repo, capture_output=True,
                                timeout=45, text=True, input='')
        self.assertEqual(result.returncode, 0, f'{host} failed. Check the CLI version and plugin installation.')
        self.assertIn(self.server.reply, result.stdout)

    def request(self, host, model):
        self.assertTrue(self.server.calls, 'no model request reached loopback')
        path, body, authenticated = self.server.calls[-1]
        self.assertEqual(path, '/responses' if host == 'codex' else '/anthropic/v1/messages')
        self.assertTrue(authenticated)
        self.assertEqual(model, body['model'])
        return body

    def test_writer(self):
        for host in ('claude', 'codex'):
            for model in self.launcher.MODELS:
                with self.subTest(host=host, model=model):
                    self.server.calls.clear()
                    argv = ['launch', host, '--model', model]
                    with patch.object(os, 'execvpe', self.launch), patch.object(sys, 'argv', argv):
                        self.launcher.main()
                    body = self.request(host, model)
                    tools = [t.get('name', t.get('type')) for t in body['tools']]
                    self.assertIn('apply_patch' if host == 'codex' else 'Skill', tools)
                    skill = '$aidlc' if host == 'codex' else '/aegisops-harness:aidlc'
                    self.assertTrue(skill in json.dumps(body), f'{host} did not load {skill}')
                    print(f'OK {host} {model} {skill}')

    def test_readiness(self):
        folder = self.repo / 'docs/specs/demo'
        folder.mkdir(parents=True)
        (folder / 'spec.md').write_text('# Fixture\n')
        model = 'deepseek-v4-pro'
        os.environ[self.launcher.REVIEW_MODEL] = model
        self.server.reply = REPORT
        run = subprocess.run

        def local_review(command, **kwargs):
            self.assertEqual(command[command.index('--sandbox') + 1], 'read-only')
            return run(self.local_codex(command), **kwargs)

        with patch.object(subprocess, 'run', local_review):
            code, report = self.reviewer.run(self.repo, 'demo', 'main', 1, mode='readiness', timeout=45)
        self.assertEqual(code, 0, report)
        self.assertEqual(report.strip(), REPORT)
        body = self.request('codex', model)
        self.assertTrue('## Readiness' in json.dumps(body['input']))


if __name__ == '__main__':
    unittest.main(verbosity=2)
