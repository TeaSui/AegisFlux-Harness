"""Exercise the committed host layouts via the registered hook commands and real lifecycle entry points."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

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
        (folder / 'README.md').write_text('---\nstatus : "planned" # approved\n---\n')
        files = {'.aidlc.json': '{}', 'docs/specs/orders/spec.md': 'original',
                 'docs/specs/orders/plan.md': 'plan', 'notes.md': 'draft'}
        for name, text in files.items():
            (self.repo / name).write_text(text + '\n')
        before = {name: (self.repo / name).read_bytes() for name in files}

        def unchanged():
            self.assertEqual({name: (self.repo / name).read_bytes() for name in files}, before)

        for host in self.plugins:
            for target, old in files.items():
                with self.subTest(host=host, target=target):
                    if host == 'codex':
                        body = f'*** Begin Patch\n*** Update File: {target}\n@@\n-{old}\n+new\n*** End Patch'
                        tool, data = 'apply_patch', {'command': body}
                    else:
                        tool, data = 'Write', {'file_path': target, 'content': 'new'}
                    code = 0 if target == 'notes.md' else 2
                    self.assertEqual(self.fire(host, 'PreToolUse', tool_name=tool, tool_input=data), code)
                    unchanged()
        move = ('*** Begin Patch\n*** Update File: notes.md\n*** Move to: .aidlc.json\n'
                '@@\n-draft\n+new\n*** End Patch')
        self.assertEqual(self.fire('codex', 'PreToolUse', tool_name='apply_patch', tool_input={'command': move}), 2)
        unchanged()

    def test_hst_3_prompt_during_binding_cancels_pending_approval(self):
        folder = self.repo / 'docs/specs/orders'
        folder.mkdir(parents=True)
        (folder / 'README.md').write_text('---\nstatus: proposed\n---\n')
        (folder / 'spec.md').write_text('original')
        (folder / 'plan.md').write_text('plan')
        for host, variable in [('codex', 'PLUGIN_DATA'), ('qoder', 'QODER_PLUGIN_DATA')]:
            with self.subTest(host=host):
                root = self.plugins[host]
                spec = importlib.util.spec_from_file_location('approval', root / 'hooks/approval.py')
                approval = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(approval)
                event = dict(cwd=str(self.repo), session_id='fixture', prompt=approval.COMMAND + ' orders')
                binding = approval.binding

                def interrupted(*args):
                    key = binding(*args)
                    self.assertTrue(key)
                    self.assertEqual(self.fire(host, 'UserPromptSubmit', prompt=new_prompt), 0)
                    return key

                cmd = 'python3 ' + shlex.quote(str(root / 'scripts/aidlc.py')) + ' approve orders'
                for new_prompt, suffix, expected in [('continue reading', '', 2),
                                                     (event['prompt'] + ' --plan', ' --plan', 0)]:
                    with self.subTest(prompt=new_prompt):
                        with patch.dict(os.environ, self.env, clear=True), patch.object(sys, 'path', sys.path.copy()):
                            with patch.object(approval, 'binding', interrupted):
                                approval.record(event, self.env[variable])
                        data = {'command': cmd + suffix}
                        self.assertEqual(self.fire(host, 'PreToolUse', tool_name='Bash', tool_input=data), expected)
                        self.assertEqual(self.fire(host, 'PreToolUse', tool_name='Bash', tool_input=data), 2)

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


class ProbeIsolation(unittest.TestCase):
    def test_hst_1_probe_ignores_inherited_git_and_home(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            project = home / 'project'
            outside = home / 'outside'
            project.mkdir()
            outside.mkdir()
            env = dict(PATH=os.environ['PATH'], HOME=str(outside), GIT_DIR=str(outside / 'unexpected.git'),
                       GIT_WORK_TREE=str(outside))
            result = subprocess.run([sys.executable, ROOT / 'evals/runtimes/run.py'], env=env, cwd=project,
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(list(outside.iterdir()), [])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)['result'], 'PASS')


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
