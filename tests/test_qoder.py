"""Replay Qoder events through the commands registered in the local marketplace package."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import sys
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class QoderHooksTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        catalog = home / 'Qoder marketplace'
        subprocess.run([sys.executable, ROOT / 'tools/package-qoder.py', catalog],
                       check=True, text=True, capture_output=True)
        marketplace = json.loads((catalog / '.qoder-plugin/marketplace.json').read_text())
        entry, = marketplace['plugins']
        self.plugin = catalog / entry['source']
        manifest = json.loads((self.plugin / '.qoder-plugin/plugin.json').read_text())
        self.assertEqual(manifest['name'], entry['name'])
        self.hooks = json.loads((self.plugin / 'hooks/hooks.json').read_text())['hooks']
        self.repo = home / 'project'
        self.env = dict(PATH=os.environ['PATH'], HOME=str(home), QODER_PLUGIN_ROOT=str(self.plugin),
                        QODER_PLUGIN_DATA=str(home / 'plugin data'), QODER_PROJECT_DIR=str(self.repo))
        subprocess.run(['git', 'init', '-q', self.repo], env=self.env, check=True)
        subprocess.run(['git', 'config', 'user.name', 'Test Approver'], cwd=self.repo, env=self.env, check=True)

    def fire(self, event, cwd=None, **fields):
        cwd = cwd or self.repo
        payload = dict(hook_event_name=event, session_id='test-session', cwd=str(cwd), **fields)
        calls = []
        for group in self.hooks[event]:
            if not re.search(group.get('matcher', ''), fields.get('tool_name', '')):
                continue
            for hook in group['hooks']:
                result = subprocess.run(['bash', '-c', hook['command']], cwd=cwd, env=self.env,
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
        folder = self.repo / 'docs/specs/orders'
        folder.mkdir(parents=True)
        (folder / 'README.md').write_text('---\nstatus: proposed\n---\n')
        (folder / 'spec.md').write_text('# Orders\n')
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

    def test_qdr_3_protected_relative_paths_from_nested_working_directory(self):
        spec = self.repo / 'docs/specs/orders'
        spec.mkdir(parents=True)
        (spec / 'README.md').write_text('---\nstatus: planned\n---\n')
        (self.repo / '.aidlc.json').write_text('{}')
        for tool, path in [('Edit', 'spec.md'), ('MultiEdit', './plan.md'), ('Write', '../../../.aidlc.json')]:
            with self.subTest(tool=tool):
                calls = self.fire('PreToolUse', cwd=spec, tool_name=tool, tool_input={'file_path': path})
                self.assertEqual(sorted(call.returncode for call in calls), [0, 2])

    def test_qdr_3_protected_paths_through_aliases(self):
        folder = self.repo / 'docs/specs/orders'
        folder.mkdir(parents=True)
        (folder / 'README.md').write_text('---\nstatus: planned\n---\n')
        for target in (folder / 'plan.md', self.repo / '.aidlc.json'):
            target.write_text('original')
            alias = self.repo / ('alias-' + target.name)
            alias.symlink_to(target)
            calls = self.fire('PreToolUse', tool_name='Write', tool_input={'file_path': alias.name})
            self.assertEqual(sorted(call.returncode for call in calls), [0, 2])
        source = self.repo / 'plan-source.md'
        source.write_text('original')
        (folder / 'spec.md').symlink_to(source)
        calls = self.fire('PreToolUse', tool_name='Edit', tool_input={'file_path': 'docs/specs/orders/spec.md'})
        self.assertEqual(sorted(call.returncode for call in calls), [0, 2])

    def test_qdr_4_project_rules_do_not_overwrite_hardlinked_team_notes(self):
        index = self.repo / 'AGENTS.md'
        index.write_bytes(b'Team policy\n')
        rules = self.repo / '.qoder/rules'
        rules.mkdir(parents=True)
        os.link(index, rules / 'aegisops-authority.md')
        result = subprocess.run(['python3', self.plugin / 'scripts/aidlc.py', 'rules', 'sync'],
                                env=self.env, cwd=self.repo, capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(index.read_bytes(), b'Team policy\n')

    def test_qdr_4_project_rules_refuse_linked_targets_before_writing(self):
        engine = self.plugin / 'scripts/aidlc.py'
        index = self.repo / 'AGENTS.md'
        for link in ('.qoder', '.qoder/rules', '.qoder/rules/aegisops-authority.md',
                     '.qoder/rules/conventions.md'):
            for action in ('init', 'sync'):
                with self.subTest(link=link, action=action), tempfile.TemporaryDirectory() as tmp:
                    project = Path(tmp)
                    subprocess.run(['git', 'init', '-q', project], env=self.env, check=True)
                    index.write_bytes(b'Team instructions\n')
                    dest = project / link
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    target = index if link.endswith('.md') else project / 'other'
                    if target != index:
                        target.mkdir()
                    dest.symlink_to(target)
                    before = set(project.rglob('*'))
                    result = subprocess.run(['python3', engine, 'rules', action], env=self.env, cwd=project,
                                            capture_output=True)
                    self.assertEqual(index.read_bytes(), b'Team instructions\n')
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(set(project.rglob('*')), before)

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

    def test_qoder_marketplace_has_one_entry_and_the_shared_engine(self):
        canonical = ROOT / 'plugins/aegisops-harness'
        for path in ('plugin.json', '.claude-plugin', '.codex-plugin', 'codex', 'hooks/codex-hooks.json'):
            self.assertFalse((self.plugin / path).exists(), path)
        for path in (canonical / 'scripts/aidlc_lib').glob('*.py'):
            self.assertEqual(path.read_bytes(), (self.plugin / path.relative_to(canonical)).read_bytes())
        expected = {f.parent.name for f in (canonical / 'skills').glob('*/SKILL.md') if f.parent.name != 'synced'}
        skills = {f.parent.name: f.read_text() for f in (self.plugin / 'skills').glob('*/SKILL.md')}
        self.assertEqual(set(skills), expected)
        spec = importlib.util.spec_from_file_location('check_setup', ROOT / 'tools/check-setup.py')
        checks = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(checks)
        self.assertEqual(list(checks.structure_errors(self.plugin)), [])
        manifest = self.plugin / 'hooks/hooks.json'
        self.assertEqual(list(checks.hook_errors(self.plugin, manifest, 'QODER_PLUGIN_ROOT')), [])
        for path in (self.plugin / 'hooks').glob('*.py'):
            self.assertTrue(checks.hook_contract(path.read_text()), path)
        for folder in ('skills', 'rules', 'agents', 'references'):
            for path in (self.plugin / folder).rglob('*.md'):
                body = path.read_text()
                self.assertNotRegex(body, r'CLAUDE_PLUGIN_ROOT|\.claude/|CLAUDE\.md|\$approve|--delegated|'
                                          r'AskUserQuestion|TaskCreate|TaskUpdate|Atlassian Rovo|Codex|Claude Code', path)
        self.assertIn('disable-model-invocation: true', skills['approve'])
        self.assertIn('model: inherit', (self.plugin / 'agents/code-reviewer.md').read_text())
        self.assertIn('QODER_PLUGIN_ROOT', skills['execute'])
        self.assertIn('config init` with no flags', skills['verify'])
        self.assertIn('No mutation testing here', skills['execute'])

    def test_changed_plan_cannot_reuse_user_approval(self):
        folder = self.repo / 'docs/specs/orders'
        folder.mkdir(parents=True)
        (folder / 'README.md').write_text('---\nstatus: specified\n---\n')
        (folder / 'plan.md').write_text('# Orders\n')
        grant, = self.fire('UserPromptSubmit', prompt='/aegisops-harness:approve orders --plan')
        self.assertEqual(grant.returncode, 0, grant.stderr)
        (folder / 'plan.md').write_text('# Changed orders\n')
        command = 'python3 ' + shlex.quote(str(self.plugin / 'scripts/aidlc.py')) + ' approve orders --plan'
        codes = [h.returncode for h in self.fire('PreToolUse', tool_name='Bash', tool_input={'command': command})]
        self.assertEqual(sorted(codes), [0, 2])

    def test_qoder_skill_denial_only_suggests_the_standalone_command(self):
        result, = self.fire('PreToolUse', tool_name='Skill', tool_input={'skill': 'aegisops-harness:approve'})
        self.assertEqual(result.returncode, 2)
        self.assertIn('/aegisops-harness:approve', result.stderr)
        self.assertNotIn('answer', result.stderr)

    def test_qoder_approval_cannot_be_replayed_or_transferred(self):
        from concurrent.futures import ThreadPoolExecutor

        folder = self.repo / 'docs/specs/orders'
        folder.mkdir(parents=True)
        (folder / 'README.md').write_text('---\nstatus: proposed\n---\n')
        (folder / 'spec.md').write_text('# Orders\n')
        command = 'python3 ' + shlex.quote(str(self.plugin / 'scripts/aidlc.py')) + ' approve orders'

        def grant():
            result, = self.fire('UserPromptSubmit', prompt='/aegisops-harness:approve orders')
            self.assertEqual(result.returncode, 0, result.stderr)

        def attempt(cwd):
            results = self.fire('PreToolUse', cwd=cwd, tool_name='Bash', tool_input={'command': command})
            return max(result.returncode for result in results)

        grant()
        self.fire('UserPromptSubmit', prompt='another task')
        self.assertEqual(attempt(self.repo), 2)
        grant()
        intent, = (Path(self.env['QODER_PLUGIN_DATA']) / 'approval-intents').glob('*.json')
        data = json.loads(intent.read_text())
        data['issued_at'] -= 301
        intent.write_text(json.dumps(data))
        self.assertEqual(attempt(self.repo), 2)
        for args in (['add', 'docs'], ['-c', 'user.email=approver@example.org', 'commit', '-qm', 'spec'],
                     ['worktree', 'add', '--detach', '-q', '../other', 'HEAD']):
            subprocess.run(['git', *args], check=True, cwd=self.repo, env=self.env)
        grant()
        self.assertEqual(attempt(self.repo.parent / 'other'), 2)
        self.assertEqual(attempt(self.repo), 2)
        grant()
        with ThreadPoolExecutor(3) as workers:
            self.assertEqual(sorted(workers.map(attempt, [self.repo] * 3)), [0, 2, 2])
