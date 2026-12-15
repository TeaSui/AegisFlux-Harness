"""Native Codex packaging and runtime adapter regression tests."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / 'plugins' / 'aegisops-harness'
HOOK = PLUGIN / 'hooks' / 'codex-pre-tool-use.py'
BUILDER = PLUGIN / 'scripts' / 'build_codex_skills.py'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ManifestTest(unittest.TestCase):
    def test_cai_5_generation(self):
        skills = {path.parent.name: path.read_text() for path in (PLUGIN / 'codex' / 'skills').glob('*/SKILL.md')}
        for text in skills.values():
            self.assertNotIn('AGENTS.mdconventions', text)
            self.assertNotIn('@AGENTS.md', text)
        self.assertIn('repository-owned', skills['learn'])
        self.assertIn('loads `AGENTS.md` automatically', skills['upgrade-service-docs'])
        self.assertIn('--mode fix --bug', skills['verify'].split('## 2. Without a spec')[1])


    def test_codex_manifest_packs_generated_skills_and_codex_hooks(self):
        manifest = json.loads((PLUGIN / 'plugin.json').read_text())
        compatibility = json.loads((PLUGIN / '.codex-plugin' / 'plugin.json').read_text())
        self.assertEqual(compatibility['skills'], './codex/skills/')
        self.assertEqual(compatibility['hooks'], './hooks/codex-hooks.json')
        self.assertNotIn('extensions', manifest)
        hooks = json.loads((PLUGIN / 'hooks' / 'codex-hooks.json').read_text())['hooks']['PreToolUse']
        self.assertEqual({entry['matcher'] for entry in hooks}, {'^Bash$', '^apply_patch$'})
        self.assertTrue(all('codex-pre-tool-use.py' in entry['hooks'][0]['command'] for entry in hooks))

    def test_all_twelve_codex_skills_match_the_single_source_generator(self):
        result = subprocess.run([sys.executable, str(BUILDER), '--check'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        names = sorted(p.parent.name for p in (PLUGIN / 'codex' / 'skills').glob('*/SKILL.md'))
        self.assertEqual(names, sorted(('aidlc', 'approve', 'execute', 'fix', 'generate-service-docs', 'integrate',
                                        'learn', 'plan', 'specify', 'test-driven-development',
                                        'upgrade-service-docs', 'verify')))
        for path in (PLUGIN / 'codex' / 'skills').glob('*/SKILL.md'):
            body = path.read_text()
            self.assertIn(f'name: {path.parent.name}', body, path)
            self.assertNotIn('${CLAUDE_PLUGIN_ROOT}', body, path)
            self.assertNotIn('Claude Code load it', body, path)
            self.assertNotIn('TaskCreate', body, path)
            self.assertNotIn('TaskUpdate', body, path)
            self.assertNotIn('codex exec', body, path)
        policy = PLUGIN / 'codex' / 'skills' / 'approve' / 'agents' / 'openai.yaml'
        self.assertIn('allow_implicit_invocation: false', policy.read_text())


class CodexHookTest(unittest.TestCase):
    def run_hook(self, payload, cwd, extra_env=None):
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), text=True,
                              capture_output=True, cwd=cwd, timeout=20,
                              env={**os.environ, 'PATH': '/usr/bin:/bin', **(extra_env or {})})

    def test_malformed_or_incomplete_codex_events_are_denied(self):
        malformed = subprocess.run([sys.executable, str(HOOK)], input='not-json', text=True, capture_output=True)
        self.assertEqual(malformed.returncode, 2)
        result = self.run_hook({'tool_name': 'Bash', 'tool_input': {'command': 'echo ok'}}, '.')
        self.assertEqual(result.returncode, 2)
        self.assertIn('working directory', result.stderr)

    def test_codex_apply_patch_blocks_edits_to_an_approved_spec(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            spec = repo / 'docs' / 'specs' / 'refunds'
            spec.mkdir(parents=True)
            (spec / 'README.md').write_text('---\nstatus: verified\n---\n')
            patch = '*** Begin Patch\n*** Update File: docs/specs/refunds/spec.md\n@@\n-old\n+new\n*** End Patch\n'
            payload = {'cwd': str(repo), 'tool_name': 'apply_patch', 'tool_input': {'command': patch}}
            result = self.run_hook(payload, repo)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn('approved', result.stderr)

    def test_unparseable_apply_patch_is_denied_instead_of_skipped(self):
        with tempfile.TemporaryDirectory() as temp:
            payload = {'cwd': temp, 'tool_name': 'apply_patch', 'tool_input': {'command': '*** Begin Patch\n???'}}
            result = self.run_hook(payload, temp)
            self.assertEqual(result.returncode, 2)
            self.assertIn('no parseable file paths', result.stderr)

    def test_cai_1_patch(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            path = 'docs/specs/refunds/spec.md'
            (repo / path).parent.mkdir(parents=True)
            (repo / path).with_name('README.md').write_text('---\nstatus: executing\n---\n')
            (repo / path).write_text('- [ ] first\nother\n- [ ] last\n')
            header = f'*** Update File: {path}\n'
            toggle = '@@\n-- [ ] first\n+- [x] first\n'
            for body, allowed in (
                    (header + toggle, True),
                    (header + toggle + ' other\n-- [ ] last\n+- [x] last\n', True),
                    (header + toggle + '-other\n+changed\n', False),
                    (header + toggle + '*** Update File: extra\n@@\n-abc\n+def\n', True),
                    (header + toggle + '*** Delete File: ' + path + '\n', False),
                    (header + '*** Move to: plain.md\n' + toggle, False),
                    ('*** Update File: plain.md\n*** Move to: ' + path + '\n' + toggle, False),
                    ('*** Update File: plain.md\n*** Move to: docs/specs/refunds/./plan.md\n' + toggle, False),
                    ('*** Update File: plain.md\n*** Move to: other.md\n' + toggle, True),
                    ('*** Update File: plain.md\n' + toggle + '*** Move to: other.md\n', False),
                    (header.replace('spec.md', 'plan.md') + toggle, False),
                    (header + '@@\n-- [ ] first\n other\n+- [x] first\n', False),
                    (header + '@@\n-- [ ] first\n+- [x] changed\n', False)):
                with self.subTest(body=body):
                    patch = '*** Begin Patch\n' + body + '*** End Patch\n'
                    event = {'cwd': temp, 'tool_name': 'apply_patch', 'tool_input': {'command': patch}}
                    result = self.run_hook(event, repo)
                    self.assertEqual(result.returncode, 0 if allowed else 2, result.stderr)



    def test_missing_secret_scanner_denies_codex_commit_command(self):
        with tempfile.TemporaryDirectory() as temp:
            subprocess.run(['git', 'init', '-q', temp], check=True)
            payload = {'cwd': temp, 'tool_name': 'Bash', 'tool_input': {'command': 'git commit -m test'}}
            result = self.run_hook(payload, temp)
            self.assertEqual(result.returncode, 2)
            self.assertRegex(result.stderr, r'gitleaks|scanner|not installed|potential secret')

    def test_explicit_codex_approval_is_one_use_and_bound_to_exact_spec(self):
        with tempfile.TemporaryDirectory() as temp:
            subprocess.run(['git', 'init', '-q', temp], check=True)
            data = Path(temp) / 'plugin-data'
            env = {'PLUGIN_DATA': str(data)}
            subprocess.run(['git', 'config', 'user.name', 'Test Operator'], cwd=temp, check=True)
            prompt = {'hook_event_name': 'UserPromptSubmit', 'cwd': temp, 'session_id': 'session-1',
                      'prompt': '$approve refunds'}
            recorded = subprocess.run([sys.executable, str(PLUGIN / 'hooks' / 'codex-approval.py')],
                                      input=json.dumps(prompt), text=True, capture_output=True, env={**os.environ, **env})
            self.assertEqual(recorded.returncode, 0, recorded.stderr)
            command = f'python3 "{PLUGIN}/scripts/aidlc.py" approve refunds'
            mismatch = self.run_hook({'hook_event_name': 'PreToolUse', 'session_id': 'session-1', 'cwd': temp,
                                      'tool_name': 'Bash', 'tool_input': {'command': command.replace('refunds', 'other')}}
                                     , temp, env)
            self.assertEqual(mismatch.returncode, 2)
            self.assertIn('does not match', mismatch.stderr)
            direct = self.run_hook({'hook_event_name': 'PreToolUse', 'session_id': 'session-1', 'cwd': temp,
                                    'tool_name': 'Bash', 'tool_input': {'command': command}}, temp, env)
            self.assertEqual(direct.returncode, 2)
            self.assertIn('type $approve', direct.stderr)

    def test_explicit_codex_approval_allows_only_the_matching_single_approve_call(self):
        with tempfile.TemporaryDirectory() as temp:
            subprocess.run(['git', 'init', '-q', temp], check=True)
            env = {'PLUGIN_DATA': str(Path(temp) / 'plugin-data')}
            subprocess.run(['git', 'config', 'user.name', 'Test Operator'], cwd=temp, check=True)
            prompt = {'hook_event_name': 'UserPromptSubmit', 'cwd': temp, 'session_id': 'session-2',
                      'prompt': '$approve refunds --plan'}
            recorded = subprocess.run([sys.executable, str(PLUGIN / 'hooks' / 'codex-approval.py')],
                                      input=json.dumps(prompt), text=True, capture_output=True, env={**os.environ, **env})
            self.assertEqual(recorded.returncode, 0, recorded.stderr)
            command = f'python3 "{PLUGIN}/scripts/aidlc.py" approve refunds --plan'
            result = self.run_hook({'hook_event_name': 'PreToolUse', 'session_id': 'session-2', 'cwd': temp,
                                    'tool_name': 'Bash', 'tool_input': {'command': command}}, temp, env)
            self.assertEqual(result.returncode, 0, result.stderr)


class CodexApprovalTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name).resolve()
        self.git_init(self.repo)
        self.data = self.repo / 'private-data'
        self.env = dict(os.environ, PLUGIN_DATA=str(self.data), AEGISOPS_CODEX_APPROVAL_VERIFIED='1')
        self.base = {'cwd': str(self.repo), 'session_id': 'test-session'}
        self.command = f'python3 "{PLUGIN}/scripts/aidlc.py" approve refunds'
        self.approval = load('approval', PLUGIN / 'hooks' / 'codex-approval.py')

    def git_init(self, path):
        subprocess.run(['git', 'init', '-q', str(path)], check=True)
        subprocess.run(['git', 'config', 'user.name', 'Synthetic Operator'], cwd=path, check=True)

    def prompt(self, text='$approve refunds', **fields):
        event = dict(self.base, hook_event_name='UserPromptSubmit', prompt=text)
        event.update(fields)
        return self.approval.record(event, self.data)

    def attempt(self, command=None, hook=HOOK, **fields):
        event = dict(self.base, hook_event_name='PreToolUse', tool_name='Bash',
                     tool_input={'command': command or self.command})
        event.update(fields)
        return subprocess.run([sys.executable, str(hook)], cwd=self.repo, input=json.dumps(event),
                              text=True, capture_output=True, env=self.env, timeout=20)

    def test_cab_1_events(self):
        for name in (None, 'Other', 'UserPromptSubmit'):
            with self.subTest(name=name):
                self.assertEqual(self.attempt(hook_event_name=name).returncode, 2)
        self.assertEqual(self.attempt(hook=PLUGIN / 'hooks' / 'integrate-gate.py').returncode, 2)
        self.assertEqual(self.attempt(tool_input={'command': None}).returncode, 2)
        for suffix in ('', ' --plan'):
            self.assertEqual(self.prompt('$approve refunds' + suffix)[0], 0)
            self.assertEqual(self.attempt(self.command + suffix).returncode, 0)
            self.assertEqual(self.attempt(self.command + suffix).returncode, 2)


    def test_cab_2_binding(self):
        other = self.repo / 'other'
        self.git_init(other)
        for change in ({'cwd': str(other)}, {'session_id': 'wrong'}, {'session_id': ''}):
            with self.subTest(change=change):
                self.assertEqual(self.prompt()[0], 0)
                self.assertEqual(self.attempt(**change).returncode, 2)
        self.assertEqual(self.prompt()[0], 0)
        subprocess.run(['git', 'config', 'user.name', 'Another Operator'], cwd=self.repo, check=True)
        self.assertEqual(self.attempt().returncode, 2)
        for cmd in (self.command + ' --by another', self.command + ' --repo other',
                    self.command.replace(' approve', ' --repo other approve'),
                    self.command + ' --plan', self.command + ' --delegated',
                    self.command.replace('refunds', 'changed'), 'cd other && ' + self.command,
                    self.command + '; true', self.command + ' && ' + self.command,
                    self.command.replace('python3', 'env python3')):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.prompt()[0], 0)
                self.assertEqual(self.attempt(cmd).returncode, 2)
        self.assertEqual(self.prompt(cwd=None)[0], 2)
        self.assertEqual(self.prompt()[0], 0)
        self.assertEqual(self.attempt('python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/aidlc.py" approve refunds').returncode, 0)


    def test_cab_3_consumption(self):
        from concurrent.futures import ThreadPoolExecutor
        import time
        path = self.approval.store_path(self.data, self.base['session_id'])
        for bad in (time.time() - 301, time.time() + 60, 'private-marker', float('nan'), None):
            with self.subTest(time=bad):
                self.assertEqual(self.prompt()[0], 0)
                intent = json.loads(path.read_text())
                self.assertNotIn('Synthetic Operator', path.read_text())
                self.assertNotIn('test-session', path.read_text())
                path.write_text(json.dumps(dict(intent, issued_at=bad)))
                result = self.attempt()
                self.assertEqual(result.returncode, 2)
                self.assertNotIn('private-marker', result.stderr)
                self.assertFalse(path.exists())
        for raw in ('{', '[]', 'null', '{"private-marker": 1}'):
            self.prompt()
            path.write_text(raw)
            result = self.attempt()
            self.assertEqual(result.returncode, 2)
            self.assertNotIn('private-marker', result.stderr)
            self.assertFalse(path.exists())
        for text in ('hello', '$approve other', '$approve refunds --plan', None):
            self.prompt()
            self.prompt(text)
            self.assertEqual(self.attempt().returncode, 2)
        self.prompt()
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        with ThreadPoolExecutor(4) as pool:
            codes = list(pool.map(lambda _: self.attempt().returncode, range(4)))
        self.assertEqual(sorted(codes), [0, 2, 2, 2])
        self.assertFalse(path.exists())


    def test_cab_4_compatibility(self):
        self.assertEqual(self.attempt('git status --short').returncode, 0)
        self.assertEqual(self.attempt(self.command.replace('approve refunds', 'status')).returncode, 0)
        guide = (ROOT / 'CODEX.md').read_text()
        for phrase in ('same Git worktree', 'own terminal', 'git config user.name', '/hooks'):
            self.assertIn(phrase, guide)
        skills = PLUGIN / 'codex' / 'skills'
        for name in ('approve', 'plan', 'specify', 'learn', 'aidlc'):
            text = (skills / name / 'SKILL.md').read_text()
            self.assertIn('$approve', text)
            self.assertNotIn('--delegated', text)
            self.assertNotIn('their `Approve` answer', text)
        self.assertIn('standalone', (skills / 'approve' / 'SKILL.md').read_text())


class CodexInstallationTest(unittest.TestCase):
    def test_cai_4_rules(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            subprocess.run(['git', 'init', '-q', temp], check=True)
            agents = repo / 'AGENTS.md'

            def run(*args):
                return subprocess.run([sys.executable, str(PLUGIN / 'scripts' / 'aidlc.py'), *args,
                                       '--repo', temp], capture_output=True, text=True)

            agents.write_bytes(b'\xffbad')
            result = run('init', 'test-discovery', '--key', 'TDS')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((repo / 'docs/specs/test-discovery/spec.md').is_file())
            self.assertEqual(agents.read_bytes(), b'\xffbad')
            original = b'# Own text\r\n\r\nTrailing  \r\n \t'
            agents.write_bytes(original)
            self.assertEqual(run('rules', 'init', '--runtime', 'codex').returncode, 0)
            generated = agents.read_bytes()
            self.assertTrue(generated.startswith(original))
            suffix = b'\r\n# Other\r\n\t'
            agents.write_bytes(generated.replace(b'## AegisOps-Harness Codex workflow', b'## stale') + suffix)
            self.assertEqual(run('rules', 'sync', '--runtime', 'codex').returncode, 0)
            self.assertEqual(agents.read_bytes(), generated + suffix)


    def test_rules_init_appends_managed_policy_and_preserves_existing_agents_text(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            subprocess.run(['git', 'init', '-q', repo], check=True)
            agents = repo / 'AGENTS.md'
            original = '# Team instructions\n\nKeep all source files formatted.\n'
            agents.write_text(original)
            result = subprocess.run([sys.executable, str(PLUGIN / 'scripts' / 'aidlc.py'), 'rules', 'init',
                                     '--runtime', 'codex', '--repo', str(repo)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            generated = agents.read_text()
            self.assertTrue(generated.startswith(original))
            self.assertIn('BEGIN AegisOps-Harness managed Codex rules', generated)
            self.assertIn('Never fabricate approvals or test evidence.', generated)
            before = generated
            subprocess.run([sys.executable, str(PLUGIN / 'scripts' / 'aidlc.py'), 'rules', 'init',
                            '--runtime', 'codex', '--repo', str(repo)], check=True, capture_output=True, text=True)
            self.assertEqual(agents.read_text(), before)
            self.assertTrue((repo / '.codex' / 'rules' / 'aegisops-authority.md').is_file())

    def test_sync_refuses_a_partial_managed_section_without_overwriting_user_content(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            subprocess.run(['git', 'init', '-q', repo], check=True)
            agents = repo / 'AGENTS.md'
            agents.write_text('# Team\n\n' + '<!-- BEGIN AegisOps-Harness managed Codex rules -->\n')
            result = subprocess.run([sys.executable, str(PLUGIN / 'scripts' / 'aidlc.py'), 'rules', 'sync',
                                     '--runtime', 'codex', '--repo', str(repo)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn('incomplete', result.stderr)


SAMPLE_REVIEW = """## Checklist
- acceptance: pass — test_example
- standards: pass — example.py:1
- tests: pass — test_example
- security: n.a. — no trust boundary

## Findings
No findings.

Verdict: APPROVE
"""


class ReadOnlyReviewerTest(unittest.TestCase):
    def reviewer_trial(self, report, mode='review', failure=False, with_spec=True, **kw):
        from unittest import mock
        module = load('codex_review', PLUGIN / 'scripts' / 'codex-review.py')
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            subprocess.run(['git', 'init', '-q', repo], check=True)
            if with_spec:
                spec = repo / 'docs' / 'specs' / 'refunds'
                spec.mkdir(parents=True)
                (spec / 'spec.md').write_text('# Spec\n')

            def invoke(args, **options):
                self.assertEqual(args[args.index('--sandbox') + 1], 'read-only')
                self.assertIn('--ephemeral', args)
                self.prompt = args[-1]
                Path(args[args.index('--output-last-message') + 1]).write_text(report)
                return subprocess.CompletedProcess(args, int(failure), stderr='private-marker')

            with mock.patch.object(module.subprocess, 'run', side_effect=invoke):
                return module.run(repo, 'refunds', 'origin/main', 1, mode=mode, **kw)

    def test_cai_2_review(self):
        good = SAMPLE_REVIEW
        ready = (good.replace('Checklist', 'Readiness').replace('acceptance', 'criteria')
                 .replace('standards', 'plan').replace('tests:', 'tasks:').replace('APPROVE', 'READY'))
        for body, mode in ((good, 'review'), (ready, 'readiness')):
            self.assertEqual(self.reviewer_trial(body, mode), (0, body))
            for bad in ('Verdict: REQUEST_CHANGES\n' + body, body + '\nmore',
                        body.replace('No findings.', ''), body.replace('security:', 'other:'),
                        body.replace('pass — test_example', 'pass'), body.replace('pass', 'fail'),
                        body.replace('No findings.', '- [ ] R1 (blocker): x:1 — bug'),
                        '## Checklist\nVerdict: APPROVE\n'):
                with self.subTest(bad=bad):
                    self.assertEqual(self.reviewer_trial(bad, mode)[0], 2)
        code, diagnostic = self.reviewer_trial(good, failure=True)
        self.assertEqual(code, 2)
        self.assertNotIn('private-marker', diagnostic)
        reject = (good.replace('acceptance: pass', 'acceptance: fail')
                  .replace('No findings.', '- [ ] R1 (blocker): x:1 — bug')
                  .replace('APPROVE', 'REQUEST_CHANGES'))
        self.assertEqual(self.reviewer_trial(reject), (0, reject))

    def test_cai_3_fix(self):
        for mode in ('review', 'readiness', 'fix'):
            self.assertEqual(self.reviewer_trial(SAMPLE_REVIEW, mode, with_spec=False)[0], 2)
        bug = 'Preserve the final newline in text'
        self.assertEqual(self.reviewer_trial(SAMPLE_REVIEW, 'fix', bug=bug)[0], 2)
        self.assertEqual(self.reviewer_trial(SAMPLE_REVIEW, 'fix', with_spec=False, bug=bug)[0], 0)
        self.assertIn(bug, self.prompt)
        self.assertIn('regression test', self.prompt)
        self.assertNotIn('Read the spec, plan', self.prompt)
        self.assertEqual(self.reviewer_trial('Verdict: APPROVE', 'fix', with_spec=False, bug=bug)[0], 2)


    def test_reviewer_runs_fresh_codex_in_read_only_mode_and_requires_verdict(self):
        module = load('codex_review', PLUGIN / 'scripts' / 'codex-review.py')
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp) / 'repo'
            repo.mkdir()
            subprocess.run(['git', 'init', '-q', repo], check=True)
            spec = repo / 'docs' / 'specs' / 'refunds'
            spec.mkdir(parents=True)
            (spec / 'spec.md').write_text('# Spec\n')
            capture = Path(temp) / 'args.txt'
            fake = Path(temp) / 'codex'
            fake.write_text('#!/usr/bin/env python3\nimport pathlib, sys\n'
                            f'pathlib.Path({str(capture)!r}).write_text(" ".join(sys.argv[1:]))\n'
                            'out = pathlib.Path(sys.argv[sys.argv.index("--output-last-message") + 1])\n'
                            f'out.write_text({SAMPLE_REVIEW!r})\n')
            fake.chmod(0o755)
            code, report = module.run(repo, 'refunds', 'origin/main', 1, executable=str(fake))
            self.assertEqual(code, 0, report)
            self.assertIn('Verdict: APPROVE', report)
            self.assertIn('--sandbox read-only', capture.read_text())
            self.assertIn('--ephemeral', capture.read_text())
            self.assertNotIn('--ask-for-approval', capture.read_text())

    def test_missing_codex_cli_fails_closed(self):
        module = load('codex_review', PLUGIN / 'scripts' / 'codex-review.py')
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            subprocess.run(['git', 'init', '-q', repo], check=True)
            spec = repo / 'docs' / 'specs' / 'refunds'
            spec.mkdir(parents=True)
            (spec / 'spec.md').write_text('# Spec\n')
            code, report = module.run(repo, 'refunds', 'main', 1, executable=str(repo / 'missing-codex'))
            self.assertEqual(code, 2)
            self.assertIn('cannot pass without a reviewer', report)


if __name__ == '__main__':
    unittest.main()
