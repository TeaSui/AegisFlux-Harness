"""Exercise the committed host layouts via the registered hook commands and real lifecycle entry points."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import unittest

from test_proof import ConfigCase, JUNIT_RUN


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = Path('plugins/aegisops-harness')


class InstalledHosts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix='host layouts ')
        cls.addClassCleanup(temp.cleanup)
        cls.plugins = {'claude': ROOT / PLUGIN}
        for host in ('codex', 'qoder'):
            catalog = Path(temp.name) / host
            subprocess.run([sys.executable, ROOT / f'tools/package-{host}.py', catalog],
                           capture_output=True, check=True)
            cls.plugins[host] = catalog / PLUGIN

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name).resolve()
        self.repo = home / 'project'
        self.env = dict(HOME=str(home), PATH=os.environ['PATH'], GIT_CONFIG_NOSYSTEM='1',
                        GIT_CONFIG_GLOBAL=os.devnull, PLUGIN_DATA=str(home / 'codex'),
                        QODER_PLUGIN_DATA=str(home / 'qoder'))
        subprocess.run(['git', 'init', '-q', self.repo], env=self.env, check=True)
        subprocess.run(['git', 'config', 'user.name', 'Fixture'], env=self.env, cwd=self.repo, check=True)

    def fire(self, host, event, **fields):
        root = self.plugins[host]
        hooks = 'codex-hooks.json' if host == 'codex' else 'hooks.json'
        groups = json.loads((root / 'hooks' / hooks).read_text())['hooks'][event]
        payload = dict(hook_event_name=event, session_id='fixture', cwd=str(self.repo), **fields)
        variable = {'claude': 'CLAUDE_PLUGIN_ROOT', 'qoder': 'QODER_PLUGIN_ROOT', 'codex': 'PLUGIN_ROOT'}[host]
        env = {**self.env, variable: str(root)}
        codes = []
        for group in groups:
            if not re.search(group.get('matcher', ''), fields.get('tool_name', '')):
                continue
            for handler in group['hooks']:
                result = subprocess.run(['bash', '-c', handler['command']], env=env, cwd=self.repo,
                                        input=json.dumps(payload), text=True, capture_output=True,
                                        timeout=handler['timeout'])
                self.assertIn(result.returncode, (0, 2), result.stderr)
                codes.append(result.returncode)
        self.assertTrue(codes, f'no handler for {host} {event}')
        return max(codes)

    def test_hst_1_host_contract(self):
        team = self.repo / 'AGENTS.md'
        original = b'# Project\r\nKeep the notes.  \r\n'
        team.write_bytes(original)
        canonical = self.plugins['claude']
        names = {f.parent.name for f in canonical.glob('skills/*/SKILL.md') if f.parent.name != 'synced'}
        self.assertIn('aidlc', names)
        subprocess.run([sys.executable, canonical / 'scripts/aidlc.py', 'init', 'orders', '--key', 'ORD'],
                       env=self.env, cwd=self.repo, check=True, capture_output=True)
        for host, root in self.plugins.items():
            with self.subTest(host=host):
                source = root / 'codex' if host == 'codex' else root
                self.assertEqual(names, {p.parent.name for p in source.glob('skills/*/SKILL.md')
                                         if p.parent.name != 'synced'})
                for module in canonical.glob('scripts/aidlc_lib/*.py'):
                    self.assertEqual(module.read_bytes(), (root / module.relative_to(canonical)).read_bytes())
                cmd = [sys.executable, root / 'scripts/aidlc.py']
                before = team.read_bytes()
                flags = ['--runtime', 'codex'] if host == 'codex' else []
                subprocess.run([*cmd, 'rules', 'init', *flags], cwd=self.repo, env=self.env,
                               check=True, capture_output=True)
                self.assertTrue(team.read_bytes().startswith(original))
                if host != 'codex':
                    self.assertEqual(team.read_bytes(), before)
                denied = subprocess.run([*cmd, 'advance', 'orders', 'specified'], env=self.env,
                                        cwd=self.repo, capture_output=True, text=True)
                self.assertEqual(denied.returncode, 1, denied.stderr)
                self.assertIn('approved_by', denied.stdout)
                state = json.loads(subprocess.check_output([*cmd, 'status', '--json'], cwd=self.repo, env=self.env))
                self.assertEqual(state['specs'][0]['stage'], 'proposed')

    def test_hst_2_registered_edits(self):
        folder = self.repo / 'docs/specs/orders'
        folder.mkdir(parents=True)
        (folder / 'README.md').write_text('---\nstatus: planned\n---\n')
        (folder / 'spec.md').write_text('original')
        (self.repo / '.aidlc.json').write_text('{}')
        for host in self.plugins:
            for target, code in [('.aidlc.json', 2), ('docs/specs/orders/spec.md', 2), ('notes.md', 0)]:
                with self.subTest(host=host, target=target):
                    if host == 'codex':
                        body = f'*** Begin Patch\n*** Update File: {target}\n@@\n-old\n+new\n*** End Patch'
                        tool, data = 'apply_patch', {'command': body}
                    else:
                        tool, data = 'Write', {'file_path': target, 'content': 'new'}
                    self.assertEqual(self.fire(host, 'PreToolUse', tool_name=tool, tool_input=data), code)
        move = '*** Begin Patch\n*** Update File: notes.md\n*** Move to: .aidlc.json\n*** End Patch'
        self.assertEqual(self.fire('codex', 'PreToolUse', tool_name='apply_patch', tool_input={'command': move}), 2)

    def test_hst_3_approval(self):
        folder = self.repo / 'docs/specs/orders'
        folder.mkdir(parents=True)
        (folder / 'README.md').write_text('---\nstatus: proposed\n---\n')
        for host, prompt in [('codex', '$approve orders'), ('qoder', '/aegisops-harness:approve orders')]:
            with self.subTest(host=host):
                command = 'python3 ' + shlex.quote(str(self.plugins[host] / 'scripts/aidlc.py')) + ' approve orders'

                def attempt(suffix=''):
                    return self.fire(host, 'PreToolUse', tool_name='Bash', tool_input={'command': command + suffix})

                (folder / 'spec.md').write_text('original')
                self.assertEqual(attempt(), 2)
                self.assertEqual(self.fire(host, 'UserPromptSubmit', prompt=prompt), 0)
                self.assertEqual(attempt(' --plan'), 2)
                self.assertEqual(attempt(), 2)
                self.assertEqual(self.fire(host, 'UserPromptSubmit', prompt=prompt), 0)
                (folder / 'spec.md').write_text('amended')
                self.assertEqual(attempt(), 2)
                self.assertEqual(self.fire(host, 'UserPromptSubmit', prompt=prompt), 0)
                self.assertEqual(attempt(), 0)
                self.assertEqual(attempt(), 2)


class BoundLifecycle(ConfigCase):
    def test_hst_4_lifecycle(self):
        self.config_on_main(JUNIT_RUN, 'ignored/junit.xml')
        self.ready()
        ci = ['ci', '--base', 'main', '--branch', 'feat/refunds']
        code, out, err = self.cli(*ci)
        self.assertEqual(code, 1, out + err)
        self.assertIn('docs/specs/refunds: the spec is at executing', out)
        self.assertIn('needs it at verified', out)
        self.assertEqual(self.advance_verified()[0], 0)
        self.commit('verified fixture')
        code, out, err = self.cli(*ci)
        self.assertEqual(code, 0, out + err)
        self.assertIn('gate verified passes', out)
        # A previous passing report must never make changed code pass.
        self.write('src/refunds/model.py', 'def refund(amount):\n    return 0\n')
        self.commit('break the verified fixture')
        code, out, err = self.cli(*ci)
        self.assertEqual(code, 1, out + err)
        self.assertIn('FAIL requirement tests failed: RFD-1', out)
