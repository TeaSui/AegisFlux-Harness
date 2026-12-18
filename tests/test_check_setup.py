"""Tests for the target-repository warnings in tools/check-setup.py.

Every git call runs with GIT_CONFIG_GLOBAL=/dev/null and GIT_CONFIG_NOSYSTEM=1, so the
user's real global config and excludes file are never read or changed.
Run: python3 -m unittest discover -s tests -v
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / 'plugins' / 'aegisops-harness'
SCRIPT = PLUGIN.parent.parent / 'tools' / 'check-setup.py'
SPEC = importlib.util.spec_from_file_location('check_setup', SCRIPT)
check_setup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_setup)

ISOLATED_ENV = {
    'GIT_CONFIG_GLOBAL': os.devnull,
    'GIT_CONFIG_NOSYSTEM': '1',
    'GIT_AUTHOR_NAME': 'test', 'GIT_AUTHOR_EMAIL': 'test@example.com',
    'GIT_COMMITTER_NAME': 'test', 'GIT_COMMITTER_EMAIL': 'test@example.com',
}


class ProjectWarningsTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, ISOLATED_ENV)
        patcher.start()
        self.addCleanup(patcher.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.repo = self.base / 'repo'
        self.repo.mkdir()
        self.git('init', '-q')

    def git(self, *args):
        return subprocess.run(['git', *args], cwd=self.repo, check=True, capture_output=True, text=True)

    def write(self, rel, text):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, *paths):
        self.git('add', *paths)
        self.git('commit', '-q', '-m', 'test')

    def warnings(self):
        top, found = check_setup.project_warnings(self.repo)
        self.assertEqual(self.repo, top)
        return found

    def assert_warns(self, fragment):
        found = self.warnings()
        self.assertTrue(any(fragment in w for w in found), '%r not in %r' % (fragment, found))

    def assert_silent(self, fragment):
        found = self.warnings()
        self.assertFalse(any(fragment in w for w in found), '%r unexpectedly in %r' % (fragment, found))

    def use_excludes_file(self, patterns):
        excludes = self.base / 'excludes'
        excludes.write_text(patterns)
        self.git('config', 'core.excludesFile', str(excludes))

    # CLAUDE.md tracked but empty at HEAD
    def test_empty_tracked_claude_md_warns(self):
        self.write('CLAUDE.md', '')
        self.commit('CLAUDE.md')
        self.write('CLAUDE.md', '# Rules\n')  # uncommitted content does not reach worktrees
        self.assert_warns('CLAUDE.md')

    def test_non_empty_claude_md_is_silent(self):
        self.write('CLAUDE.md', '# Rules\n')
        self.commit('CLAUDE.md')
        self.assert_silent('CLAUDE.md')

    def test_untracked_claude_md_is_silent(self):
        self.write('README.md', 'x\n')
        self.commit('README.md')
        self.assert_silent('CLAUDE.md')

    # .claude/rules untracked or ignored
    def test_ignored_rules_dir_warns(self):
        self.write('.gitignore', '.claude\n')
        self.write('.claude/rules/backward-compatible.md', '# rule\n')
        self.commit('.gitignore')
        self.assert_warns('.claude/rules/ is ignored')

    def test_untracked_rules_dir_warns(self):
        self.write('.claude/rules/backward-compatible.md', '# rule\n')
        self.write('README.md', 'x\n')
        self.commit('README.md')
        self.assert_warns('.claude/rules/ is untracked')

    def test_tracked_rules_dir_is_silent(self):
        self.write('.claude/rules/backward-compatible.md', '# rule\n')
        self.commit('.claude/rules/backward-compatible.md')
        self.assert_silent('.claude/rules')

    # docs/ ignored, e.g. by a personal core.excludesFile
    def test_docs_ignored_by_excludes_file_warns(self):
        self.use_excludes_file('docs/*\n')
        self.assert_warns('docs/')

    def test_docs_not_ignored_is_silent(self):
        self.use_excludes_file('*.log\n')
        self.assert_silent('docs/')

    def test_repo_negation_overrides_excludes_file(self):
        self.use_excludes_file('docs/*\n')
        self.write('.gitignore', '!/docs/\n!/docs/**\n')
        self.assert_silent('docs/')

    def test_not_a_git_repo_returns_nothing(self):
        outside = self.base / 'plain'
        outside.mkdir()
        self.assertEqual((None, []), check_setup.project_warnings(outside))


class CheckSetupCliTest(unittest.TestCase):
    def test_project_warnings_do_not_fail_the_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp).resolve()
            env = dict(os.environ, **ISOLATED_ENV)
            subprocess.run(['git', 'init', '-q'], cwd=repo, check=True, env=env)
            (repo / 'CLAUDE.md').write_text('')
            subprocess.run(['git', 'add', 'CLAUDE.md'], cwd=repo, check=True, env=env)
            subprocess.run(['git', 'commit', '-q', '-m', 'empty'], cwd=repo, check=True, env=env)
            result = subprocess.run([sys.executable, str(SCRIPT), '--project', str(repo)],
                                    capture_output=True, text=True, env=env, timeout=120)
        report = json.loads(result.stdout)
        self.assertEqual('PASS', report['status'], report['errors'])
        self.assertEqual(0, result.returncode)
        self.assertTrue(any('CLAUDE.md' in w for w in report['warnings']), report['warnings'])



class PluginIntegrityTest(unittest.TestCase):
    """check-setup.py run against a scratch copy of the plugin with one defect injected."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.copy = Path(tmp.name) / 'repo'
        import shutil
        skip = shutil.ignore_patterns('.git', '__pycache__', '.idea', 'node_modules')
        shutil.copytree(ROOT, self.copy, ignore=lambda folder, names: set(skip(folder, names)) | {
            n for n in names if (Path(folder) / n).is_symlink()})  # no local convenience links
        self.root = self.copy / 'plugins' / 'aegisops-harness'  # what check-setup is pointed at

    def check(self):
        result = subprocess.run([sys.executable, str(self.copy / 'tools' / 'check-setup.py'), '--root',
                                 str(self.root), '--project', str(self.root)], capture_output=True, text=True,
                                timeout=60)
        return json.loads(result.stdout)

    def test_clean_copy_passes(self):
        self.assertEqual(self.check()['errors'], [])

    def test_fmt_1_sections_ignore_headings_in_examples(self):
        for name, broken in [
            ('skills/plan/SKILL.md', '# Plan\n## Inputs\nrequest\n## Steps\nrun\n'
                                    '```markdown\n## Stop conditions\nwait\n```\n## Output\nplan'),
            ('codex/skills/plan/SKILL.md', '# Plan\n## Output\nplan\n## Inputs\nrequest\n'
                                          '## Steps\nrun\n## Stop conditions\nwait'),
            ('agents/code-reviewer.md', '# Review\n## Permissions\n## Inputs\ndiff\n## Steps\nread\n'
                                        '## Stop conditions\nstop\n## Output\nreport'),
            ('references/amend-spec.md', '# Amend\n## Use when\nblocked\n## Guidance\nedit\n'
                                         '## Verification\ncheck\n## Verification\ncheck'),
        ]:
            path = self.root / name
            meta, separator, _ = path.read_text().partition('\n---\n')
            path.write_text(meta + separator + broken if separator else broken)
        errors = self.check()['errors']
        for rel in ('skills/plan/SKILL.md', 'codex/skills/plan/SKILL.md',
                    'agents/code-reviewer.md', 'references/amend-spec.md'):
            self.assertTrue(any(e.startswith(rel + ': structure') for e in errors), errors)

    def test_fmt_1_sections_recognize_indented_headings_and_tab_separators(self):
        for tree, extra in [('skills', ' ## Steps'), ('codex/skills', '##\tSteps')]:
            skill = self.root / tree / 'plan/SKILL.md'
            skill.write_text(skill.read_text().replace('## Steps\n', f'## Steps\n{extra}\n', 1))
        errors = self.check()['errors']
        for tree in ('skills', 'codex/skills'):
            self.assertTrue(any(e.startswith(f'{tree}/plan/SKILL.md: structure') for e in errors), errors)

    def test_fmt_2_public_hints_must_be_nonblank_strings(self):
        for tree in ('skills', 'codex/skills'):
            skill = self.root / tree / 'fix/SKILL.md'
            original = skill.read_text()
            hint = next(line for line in original.splitlines() if line.startswith('argument-hint:'))
            for value in ('"   "', 'null', '# missing', 'false', '[]', '"\\t"'):
                with self.subTest(tree=tree, hint=value):
                    skill.write_text(original.replace(hint, 'argument-hint: ' + value))
                    errors = list(check_setup.structure_errors(self.root))
                    self.assertTrue(any(e.startswith(f'{tree}/fix/SKILL.md: structure') for e in errors), errors)
            skill.write_text(original)

    def test_fmt_2_contracts_for_rules_hooks_and_commands(self):
        (self.root / 'rules/evidence.md').write_text('# Evidence\n\n- **Run tests.**\n  - Why this matters.\n')
        (self.root / 'hooks/codex-approval.py').write_text('"""A hook."""\n')
        skill = self.root / 'skills/fix/SKILL.md'
        skill.write_text(skill.read_text().replace('argument-hint:', 'typo:'))
        errors = ' '.join(self.check()['errors'])
        for rel in ('rules/evidence.md', 'hooks/codex-approval.py', 'skills/fix/SKILL.md'):
            self.assertIn(rel + ': structure', errors)

    def test_fmt_3_hooks_require_scoped_commands_with_timeouts(self):
        for name in ('hooks.json', 'codex-hooks.json'):
            path = self.root / 'hooks' / name
            manifest = json.loads(path.read_text())
            first, second = manifest['hooks']['PreToolUse'][:2]
            del first['matcher']
            second['hooks'][0]['timeout'] = 0
            path.write_text(json.dumps(manifest))
        errors = self.check()['errors']
        for name in ('hooks.json', 'codex-hooks.json'):
            self.assertIn(name + ': PreToolUse[0] needs a matcher', errors)
            self.assertIn(name + ': PreToolUse[1] needs a positive timeout', errors)

    def test_fmt_3_hooks_reject_unscoped_additional_tool_events(self):
        for name in ('hooks.json', 'codex-hooks.json'):
            path = self.root / 'hooks' / name
            manifest = json.loads(path.read_text())
            manifest['hooks']['PostToolUse'] = [{'hooks': manifest['hooks']['PreToolUse'][0]['hooks']}]
            path.write_text(json.dumps(manifest))
        errors = self.check()['errors']
        for name in ('hooks.json', 'codex-hooks.json'):
            self.assertIn(name + ': PostToolUse[0] needs a matcher', errors)

    def test_fmt_3_hooks_reject_broad_or_invalid_matchers_and_missing_prompt_hook(self):
        path = self.root / 'hooks/codex-hooks.json'
        manifest = json.loads(path.read_text())
        del manifest['hooks']['UserPromptSubmit']
        first, second = manifest['hooks']['PreToolUse']
        first['matcher'], second['matcher'] = '^.*$', '[bad'
        path.write_text(json.dumps(manifest))
        errors = ' '.join(self.check()['errors'])
        self.assertIn('codex-hooks.json: missing UserPromptSubmit', errors)
        for index in range(2):
            self.assertIn(f'codex-hooks.json: PreToolUse[{index}] needs a scoped matcher', errors)

    def test_fmt_5_invocation_detects_stale_policy_and_missing_skill(self):
        root = self.root / 'codex/skills'
        policy = root / 'fix/agents/openai.yaml'
        policy.parent.mkdir()
        policy.write_text('policy:\n  allow_implicit_invocation: false\n')
        path = self.root / 'skills/learn/SKILL.md'
        path.rename(path.with_suffix('.old'))
        result = subprocess.run([sys.executable, self.root / 'scripts/build_codex_skills.py', '--check'],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('fix/agents/openai.yaml', result.stderr)
        self.assertIn('learn/SKILL.md', result.stderr)

    def test_a_shipped_file_that_nothing_names_fails(self):
        # CONTRIBUTING: references/ is never auto-loaded, so a file nothing names is dead weight in every
        # install. A skill's sibling file counts when its own folder names it.
        (self.root / 'references' / 'orphan.md').write_text('# Orphan\n\nNothing points here.\n')
        (self.root / 'skills' / 'plan' / 'lonely.md').write_text('# Lonely\n')
        errors = ' '.join(self.check()['errors'])
        self.assertIn('references/orphan.md is named by no other file', errors)
        self.assertIn('skills/plan/lonely.md is named by no other file', errors)

    def test_a_package_over_its_budget_fails(self):
        big = self.root / 'references' / 'documentation-layout.md'
        big.write_text(big.read_text() + '\n' + 'x' * (900 * 1024))
        errors = ' '.join(self.check()['errors'])
        self.assertIn('package budget', errors)
        self.assertIn('KB', errors)

    def test_dangling_skill_reference_fails(self):
        rule = self.root / 'references' / 'security-review' / 'checklist.md'
        rule.write_text(rule.read_text() + '\nThen run /aegisops-harness:no-such-skill.\n')
        (self.root / 'hooks' / 'integrate-gate.py').write_text(
            (self.root / 'hooks' / 'integrate-gate.py').read_text() + '\n# see aegisops-harness:missing-command\n')
        errors = ' '.join(self.check()['errors'])
        self.assertIn('aegisops-harness:missing-command', errors)
        self.assertIn('no-such-skill', errors)

    def test_bare_agent_name_fails(self):
        # Claude Code registers plugin agents as aegisops-harness:<name>; a bare subagent_type is "not found".
        rule = self.root / 'references' / 'security-review' / 'checklist.md'
        rule.write_text(rule.read_text() + '\nDispatch `code-reviewer` for the API.\n')
        errors = ' '.join(self.check()['errors'])
        self.assertIn('references/security-review/checklist.md', errors)
        self.assertIn('must be named aegisops-harness:code-reviewer', errors)

    def test_namespaced_agent_name_and_agent_file_paths_pass(self):
        rule = self.root / 'references' / 'security-review' / 'checklist.md'
        rule.write_text(rule.read_text() + '\nDispatch `aegisops-harness:code-reviewer`; read '
                        'agents/code-reviewer.md.\n')
        self.assertEqual(self.check()['errors'], [])

    def test_stale_map_and_unphased_skill_fail(self):
        (self.copy / 'HOW-IT-WORKS.md').write_text('# old\n')
        self.assertIn('HOW-IT-WORKS.md is stale', ' '.join(self.check()['errors']))
        subprocess.run([sys.executable, str(self.copy / 'tools' / 'map.py')], check=True, capture_output=True)
        new = self.root / 'skills' / 'brand-new' / 'SKILL.md'
        new.parent.mkdir()
        new.write_text('---\nname: brand-new\ndescription: Use when testing.\n---\n# x\n')
        self.assertIn('skills in no phase', ' '.join(self.check()['errors']))

    def test_eta_14_version_drift_fails(self):
        # 5.0.0 shipped a README that said 4.0.0 while check-setup said PASS.
        version = json.loads((self.root / '.claude-plugin' / 'plugin.json').read_text())['version']
        readme = self.copy / 'README.md'
        readme.write_text(readme.read_text() + '\n**Version 0.0.1** of the plugin.\n')
        self.assertIn('README.md names version 0.0.1; plugin.json says ' + version, ' '.join(self.check()['errors']))

    def test_eta_14_changelog_must_lead_with_the_manifest_version(self):
        changelog = self.copy / 'CHANGELOG.md'
        changelog.write_text(changelog.read_text().replace('\n## ', '\n## 0.0.1 — 2020-01-01\n\nOld.\n\n## ', 1))
        self.assertIn('CHANGELOG.md leads with 0.0.1', ' '.join(self.check()['errors']))

    def test_hook_with_syntax_error_fails(self):
        (self.root / 'hooks' / 'broken.py').write_text('def oops(:\n')
        self.assertIn('hooks/broken.py', ' '.join(self.check()['errors']))

    def test_each_root_is_checked_on_its_own(self):
        rule = self.root / 'references' / 'security-review' / 'checklist.md'
        rule.write_text(rule.read_text() + '\nThen run /aegisops-harness:no-such-skill.\n')
        probe = (
            'import importlib.util, json, sys, io, contextlib\n'
            'spec = importlib.util.spec_from_file_location("cs", sys.argv[1]); m = importlib.util.module_from_spec(spec)\n'
            'spec.loader.exec_module(m)\n'
            'for root in sys.argv[2:]:\n'
            '    sys.argv = ["x", "--root", root, "--project", root]; out = io.StringIO()\n'
            '    with contextlib.redirect_stdout(out): m.main()\n'
            '    print(json.dumps(json.loads(out.getvalue())["errors"]))\n')
        result = subprocess.run([sys.executable, '-c', probe, str(ROOT / 'tools' / 'check-setup.py'), str(PLUGIN),
                                 str(self.root)], capture_output=True, text=True, timeout=120)
        first, second = [json.loads(line) for line in result.stdout.splitlines()[-2:]]
        self.assertEqual(first, [])
        self.assertIn('no-such-skill', ' '.join(second))

    def test_check_setup_does_not_touch_the_real_state_dir(self):
        home = self.root.parent / 'home'
        stale = home / '.claude' / 'state' / 'tdd' / 'old.json'
        stale.parent.mkdir(parents=True)
        stale.write_text('{}')
        os.utime(stale, (0, 0))
        subprocess.run([sys.executable, str(self.copy / 'tools' / 'check-setup.py'), '--root', str(self.root),
                        '--project', str(self.root)], capture_output=True, text=True, timeout=60,
                       env={**os.environ, 'HOME': str(home)})
        self.assertTrue(stale.exists())


    def test_bundled_file_ignored_by_git_fails(self):
        # Seen for real: a global `verif*` exclude kept skills/verify out of every release.
        env = {**os.environ, **ISOLATED_ENV}
        excludes = self.copy.parent / 'excludes'
        excludes.write_text('verif*\n')
        for args in (['init', '-q'], ['config', 'core.excludesFile', str(excludes)]):
            subprocess.run(['git', *args], cwd=self.copy, env=env, check=True, capture_output=True)
        gitignore = self.copy / '.gitignore'
        gitignore.write_text('\n'.join(l for l in gitignore.read_text().splitlines() if 'verify' not in l) + '\n')
        result = subprocess.run([sys.executable, str(self.copy / 'tools' / 'check-setup.py'), '--root', str(self.root),
                                 '--project', str(self.copy)], capture_output=True, text=True, timeout=60, env=env)
        self.assertIn('skills/verify/SKILL.md', ' '.join(json.loads(result.stdout)['errors']))


if __name__ == '__main__':
    unittest.main()
