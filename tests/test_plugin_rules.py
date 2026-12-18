"""The plugin's rules (`rules/*.md`, copied into a project by `aidlc rules init`) and the spec-guard hook, which enforces
the one rule a file can enforce. Run: python3 -m unittest tests.test_plugin_rules -v
"""
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

PLUGIN = pathlib.Path(__file__).resolve().parent.parent / 'plugins' / 'aegisops-harness'
GUARD = PLUGIN / 'hooks' / 'spec-guard.py'
RULES = sorted((PLUGIN / 'rules').glob('*.md'))
BUDGET_BYTES = 4608  # every session pays for these


def run(hook, payload, env=None):
    return subprocess.run([sys.executable, str(hook)], input=json.dumps(payload), capture_output=True, text=True,
                          env={**os.environ, **(env or {})})


class RulesFilesTest(unittest.TestCase):
    def test_the_rules_exist_and_are_small(self):
        self.assertEqual([p.stem for p in RULES], ['authority', 'evidence', 'execution', 'spec-integrity', 'stop-and-ask'])
        self.assertLessEqual(sum(p.stat().st_size for p in RULES), BUDGET_BYTES)

    def test_wrong_code_is_rewritten_never_patched_around(self):
        text = (PLUGIN / 'rules' / 'execution.md').read_text()
        self.assertIn('rewrite', text)
        self.assertRegex(text, r'(?i)flag|shim|wrapper|special case')

    def test_code_never_narrates_its_own_past(self):
        text = (PLUGIN / 'rules' / 'execution.md').read_text()
        self.assertRegex(text, r'(?i)git history')
        self.assertRegex(text, r'(?i)comment')
        reviewer = (PLUGIN / 'agents' / 'code-reviewer.md').read_text()
        self.assertRegex(reviewer, r'(?i)comment[^\n]*(past|history|earlier)')

    def test_each_rule_says_why_or_what_instead(self):
        for path in RULES:
            text = path.read_text()
            self.assertTrue(text.startswith('# '), path.name)
            self.assertRegex(text, r'(?i)why|instead|because', path.name)


class SpecGuardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)

    def spec(self, status, slug='refunds'):
        folder = self.root / 'docs' / 'specs' / slug
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'README.md').write_text(f'---\nstatus: {status}\nkey: RFD\n---\n# x\n')
        return folder

    def edit(self, path, tool='Edit', env=None):
        return run(GUARD, {'tool_name': tool, 'tool_input': {'file_path': str(path)}}, env)

    def test_the_spec_is_editable_only_while_proposed(self):
        folder = self.spec('proposed')
        self.assertEqual(self.edit(folder / 'spec.md').returncode, 0)
        for status in ('specified', 'planned', 'executing', 'verified', 'learned'):
            (folder / 'README.md').write_text(f'---\nstatus: {status}\n---\n')
            blocked = self.edit(folder / 'spec.md')
            self.assertEqual(blocked.returncode, 2, status)
            self.assertIn('advance refunds proposed --back', blocked.stderr)

    def test_the_plan_is_editable_until_it_is_approved_and_planned(self):
        folder = self.spec('specified')
        self.assertEqual(self.edit(folder / 'plan.md').returncode, 0)
        (folder / 'README.md').write_text('---\nstatus: planned\n---\n')
        blocked = self.edit(folder / 'plan.md', 'MultiEdit')
        self.assertEqual(blocked.returncode, 2)
        self.assertIn('advance refunds specified --back', blocked.stderr)

    def test_other_files_other_tools_and_unknown_specs_pass(self):
        folder = self.spec('executing')
        for name in ('tasks.md', 'review.md', 'README.md'):
            self.assertEqual(self.edit(folder / name).returncode, 0, name)
        self.assertEqual(run(GUARD, {'tool_name': 'Read', 'tool_input': {'file_path': str(folder / 'spec.md')}}).returncode, 0)
        self.assertEqual(self.edit(self.root / 'docs' / 'specs' / 'ghost' / 'spec.md').returncode, 0)  # no README
        self.assertEqual(self.edit(self.root / 'notes' / 'spec.md').returncode, 0)  # not under docs/specs/<slug>/

    def test_ticking_an_acceptance_box_is_not_a_change_of_the_spec(self):
        """review step 6 ticks the `Verify: check|manual` boxes by hand while the spec is verified."""
        folder = self.spec('verified')
        spec = folder / 'spec.md'
        spec.write_text('## Acceptance Criteria\n- [ ] RFD-1: a (Verify: check)\n- [ ] RFD-2: b\n')
        tick = {'old_string': '- [ ] RFD-1: a', 'new_string': '- [x] RFD-1: a'}
        edit = run(GUARD, {'tool_name': 'Edit', 'tool_input': {'file_path': str(spec), **tick}})
        self.assertEqual(edit.returncode, 0, edit.stderr)
        multi = run(GUARD, {'tool_name': 'MultiEdit', 'tool_input': {'file_path': str(spec), 'edits': [tick]}})
        self.assertEqual(multi.returncode, 0, multi.stderr)
        write = run(GUARD, {'tool_name': 'Write', 'tool_input': {
            'file_path': str(spec), 'content': spec.read_text().replace('- [ ] RFD-1', '- [x] RFD-1')}})
        self.assertEqual(write.returncode, 0, write.stderr)
        reword = {'old_string': '- [ ] RFD-1: a', 'new_string': '- [x] RFD-1: a different criterion'}
        self.assertEqual(run(GUARD, {'tool_name': 'Edit', 'tool_input': {'file_path': str(spec), **reword}}).returncode, 2)
        rewrite = run(GUARD, {'tool_name': 'Write', 'tool_input': {
            'file_path': str(spec), 'content': spec.read_text().replace('- [ ] RFD-1: a', '- [x] RFD-1: z')}})
        self.assertEqual(rewrite.returncode, 2)

    def test_learn_may_amend_the_spec_it_then_has_approved_again(self):
        """Learn: a yes amends spec.md or plan.md, then `aidlc approve` records it again."""
        folder = self.spec('integrated')
        self.assertEqual(self.edit(folder / 'spec.md').returncode, 0)
        self.assertEqual(self.edit(folder / 'plan.md').returncode, 0)
        (folder / 'README.md').write_text('---\nstatus: learned\n---\n')
        self.assertEqual(self.edit(folder / 'spec.md').returncode, 2)

    def test_an_unknown_status_fails_open_and_the_message_asks_the_user_first(self):
        folder = self.spec('Accepted?')
        self.assertEqual(self.edit(folder / 'spec.md').returncode, 0)
        (folder / 'README.md').write_text('---\nstatus: executing\n---\n')
        self.assertIn('ask the user', self.edit(folder / 'spec.md').stderr)

    def test_off_switch_and_bad_input(self):
        folder = self.spec('executing')
        self.assertEqual(self.edit(folder / 'spec.md', env={'AEGISOPS_HARNESS_SPEC_GUARD': 'off'}).returncode, 0)
        bad = subprocess.run([sys.executable, str(GUARD)], input='nope', capture_output=True, text=True)
        self.assertEqual(bad.returncode, 0)

    def test_its_stages_are_the_engines(self):
        sys.path.insert(0, str(PLUGIN / 'scripts'))
        from aidlc_lib.core import STAGES as engine  # noqa: E402
        spec = importlib.util.spec_from_file_location('spec_guard', GUARD)
        guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guard)
        self.assertEqual(tuple(guard.STAGES), tuple(engine))

    def test_it_is_registered_on_the_file_edit_tools(self):
        hooks = json.loads((PLUGIN / 'hooks' / 'hooks.json').read_text())['hooks']['PreToolUse']
        entry = [e for e in hooks if e['matcher'] == '^(Edit|Write|MultiEdit)$'][0]
        self.assertTrue(any('spec-guard.py' in h['command'] for h in entry['hooks']))


if __name__ == '__main__':
    unittest.main()
