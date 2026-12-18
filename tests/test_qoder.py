"""Replay Qoder events through the commands registered in the local marketplace package."""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class QoderHooksTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        marketplace = json.loads((ROOT / '.qoder-plugin/marketplace.json').read_text())
        entry, = marketplace['plugins']
        self.plugin = home / 'plugin with spaces'
        shutil.copytree(ROOT / entry['source'], self.plugin, ignore=shutil.ignore_patterns('__pycache__'))
        manifest = json.loads((self.plugin / '.qoder-plugin/plugin.json').read_text())
        self.assertEqual(manifest['name'], entry['name'])
        self.hooks = json.loads((self.plugin / 'hooks/hooks.json').read_text())['hooks']
        self.repo = home / 'project'
        self.env = dict(PATH=os.environ['PATH'], HOME=str(home), QODER_PLUGIN_ROOT=str(self.plugin),
                        QODER_PLUGIN_DATA=str(home / 'plugin data'), QODER_PROJECT_DIR=str(self.repo))
        subprocess.run(['git', 'init', '-q', self.repo], env=self.env, check=True)
        subprocess.run(['git', 'config', 'user.name', 'Test Approver'], cwd=self.repo, env=self.env, check=True)

    def fire(self, event, **fields):
        payload = dict(hook_event_name=event, session_id='test-session', cwd=str(self.repo), **fields)
        calls = []
        for group in self.hooks[event]:
            if not re.search(group.get('matcher', ''), fields.get('tool_name', '')):
                continue
            for hook in group['hooks']:
                result = subprocess.run(['bash', '-c', hook['command']], cwd=self.repo, env=self.env,
                                        text=True, capture_output=True, input=json.dumps(payload),
                                        timeout=hook['timeout'])
                self.assertIn(result.returncode, (0, 2), result.stderr)
                calls.append(result)
        self.assertTrue(calls, f'No handler for {event}')
        return calls

    def test_qdr_1_session_resolves_installed_engine_and_reference_paths(self):
        start, = self.fire('SessionStart', source='startup')
        self.assertEqual(start.returncode, 0)
        self.assertIn(shlex.quote(str(self.plugin)), start.stdout)
        self.assertIn(shlex.quote(str(self.plugin / 'scripts/aidlc.py')), start.stdout)
        self.assertNotIn(self.env['QODER_PLUGIN_DATA'], start.stdout)
        self.assertTrue((self.plugin / 'references/readiness-review.md').is_file())

    def test_qdr_2_approval_is_single_use_across_registered_hooks(self):
        command = 'python3 ' + shlex.quote(str(self.plugin / 'scripts/aidlc.py')) + ' approve orders'

        def attempt():
            calls = self.fire('PreToolUse', tool_name='Bash', tool_input={'command': command})
            return sorted(call.returncode for call in calls)

        self.assertEqual(attempt(), [0, 2])
        prompt, = self.fire('UserPromptSubmit', prompt='/aegisops-harness:approve orders')
        self.assertEqual(prompt.returncode, 0, prompt.stderr)
        self.assertEqual(attempt(), [0, 0])
        self.assertEqual(attempt(), [0, 2])

    def test_qdr_3_protected_files_and_ordinary_edits(self):
        spec = self.repo / 'docs/specs/orders'
        spec.mkdir(parents=True)
        (spec / 'README.md').write_text('---\nstatus: planned\n---\n')
        (self.repo / '.aidlc.json').write_text('{}')
        for path in ('.aidlc.json', 'docs/specs/orders/plan.md', 'docs/specs/orders/spec.md', 'src/example.py'):
            with self.subTest(path=path):
                calls = self.fire('PreToolUse', tool_name='Write', tool_input={'file_path': path, 'content': 'edit'})
                expected = [0, 0] if path.startswith('src/') else [0, 2]
                self.assertEqual(sorted(call.returncode for call in calls), expected)

    def test_qdr_4_project_rules_preserve_team_memory_and_follow_the_manifest(self):
        index = self.repo / 'AGENTS.md'
        original = b'# My project\r\n\r\nKeep local notes.  \r\n'
        index.write_bytes(original)
        engine = self.plugin / 'scripts/aidlc.py'
        rules = self.repo / '.qoder/rules'
        for action in ('init', 'sync'):
            subprocess.run(['python3', engine, 'rules', action], env=self.env, cwd=self.repo,
                           check=True, capture_output=True)
            self.assertEqual(index.read_bytes(), original)
            version = json.loads((self.plugin / '.qoder-plugin/plugin.json').read_text())['version']
            authority = rules / 'aegisops-authority.md'
            self.assertIn(version, authority.read_text())
            self.assertIn('/aegisops-harness:approve', authority.read_text())
            if action == 'init':
                (rules / 'conventions.md').write_text('# Local conventions\n')
                authority.write_text('stale')
        self.assertEqual((rules / 'conventions.md').read_text(), '# Local conventions\n')
