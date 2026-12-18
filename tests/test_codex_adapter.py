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
    def test_codex_manifest_packs_generated_skills_and_codex_hooks(self):
        manifest = json.loads((PLUGIN / 'plugin.json').read_text())
        compatibility = json.loads((PLUGIN / '.codex-plugin' / 'plugin.json').read_text())
        self.assertEqual(compatibility['skills'], './codex/skills/')
        self.assertEqual(compatibility['hooks'], './hooks/codex-hooks.json')
        self.assertNotIn('extensions', manifest)
        hooks = json.loads((PLUGIN / 'hooks' / 'codex-hooks.json').read_text())['hooks']['PreToolUse']
        self.assertEqual({entry['matcher'] for entry in hooks}, {'^Bash$', '^apply_patch$'})
        self.assertTrue(all('codex-pre-tool-use.py' in entry['hooks'][0]['command'] for entry in hooks))

    def test_fmt_4_projection_keeps_host_paths_and_commands(self):
        skills = {p.parent.name: p.read_text() for p in (PLUGIN / 'codex/skills').glob('*/SKILL.md')}
        for name, text in skills.items():
            for invalid in ('@AGENTS.md', 'AGENTS.mdconventions', 'AskUserQuestion', '$code-reviewer'):
                self.assertNotIn(invalid, text, name)
        for name in ('approve', 'plan', 'specify', 'aidlc', 'learn'):
            self.assertNotIn('--delegated', skills[name])
            self.assertIn('$approve', skills[name])
        self.assertIn('rules init --runtime codex', skills['specify'])
        self.assertIn('repository-owned', skills['learn'])
        self.assertIn('loads `AGENTS.md` automatically', skills['upgrade-service-docs'])
        self.assertIn('scripts/codex-review.py"', skills['verify'])
        self.assertIn('--mode fix --bug', skills['verify'])
        self.assertIn('--base <round-1-sha> --round 2', skills['verify'])
        self.assertIn('git rev-parse HEAD', skills['verify'])
        self.assertNotIn('(delegated in request)', skills['specify'])
        self.assertIn('--mode readiness', skills['plan'])
        for name in ('generate-service-docs', 'upgrade-service-docs'):
            self.assertIn('index limit excludes the managed rules', skills[name])
        self.assertNotIn('conventions.md', skills['learn'])

    def test_all_codex_skills_match_the_single_source_generator(self):
        result = subprocess.run([sys.executable, str(BUILDER), '--check'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        names = sorted(p.parent.name for p in (PLUGIN / 'codex' / 'skills').glob('*/SKILL.md'))
        self.assertEqual(names, sorted(p.parent.name for p in (PLUGIN / 'skills').glob('*/SKILL.md')
                                       if p.parent.name != 'synced'))
        for path in (PLUGIN / 'codex' / 'skills').glob('*/SKILL.md'):
            body = path.read_text()
            self.assertIn(f'name: {path.parent.name}', body, path)
            self.assertNotIn('${CLAUDE_PLUGIN_ROOT}', body, path)
            self.assertNotIn('Claude Code load it', body, path)
            self.assertNotIn('TaskCreate', body, path)
            self.assertNotIn('TaskUpdate', body, path)
            self.assertNotIn('codex exec', body, path)

    def test_fmt_5_invocation_is_explicit_for_sensitive_commands(self):
        for name in ('approve', 'generate-service-docs', 'upgrade-service-docs'):
            policy = PLUGIN / 'codex' / 'skills' / name / 'agents' / 'openai.yaml'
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

    def test_protect_pinned_config_and_patch_move_targets(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config = root / '.aidlc.json'
            def patch(body):
                data = {'command': '*** Begin Patch\n' + body + '\n*** End Patch\n'}
                return self.run_hook({'cwd': temp, 'tool_name': 'apply_patch', 'tool_input': data}, root)
            self.assertEqual(patch('*** Add File: .aidlc.json\n+{}').returncode, 0)
            config.write_text('{}')
            (root / 'alias').symlink_to(config)
            for body in ('*** Update File: .aidlc.json\n@@\n-{}\n+other',
                         '*** Delete File: .aidlc.json',
                         '*** Update File: source\n*** Move to: .aidlc.json\n@@\n-old\n+other',
                         '*** Update File: alias\n@@\n-{}\n+other'):
                with self.subTest(body=body):
                    result = patch(body)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn('config-guard', result.stderr)
            spec = root / 'docs/specs/orders'
            spec.mkdir(parents=True)
            (spec / 'README.md').write_text('---\nstatus: verified\n---\n')
            self.assertEqual(patch('*** Update File: source\n*** Move to: docs/specs/orders/spec.md').returncode, 2)
            self.assertEqual(patch('*** Update File: docs/specs/orders/spec.md\n@@\n-- [ ] task\n+- [x] task').returncode, 0)

    def test_unparseable_apply_patch_is_denied_instead_of_skipped(self):
        with tempfile.TemporaryDirectory() as temp:
            payload = {'cwd': temp, 'tool_name': 'apply_patch', 'tool_input': {'command': '*** Begin Patch\n???'}}
            result = self.run_hook(payload, temp)
            self.assertEqual(result.returncode, 2)
            self.assertIn('no parseable file paths', result.stderr)

    def test_missing_secret_scanner_denies_codex_commit_command(self):
        with tempfile.TemporaryDirectory() as temp:
            subprocess.run(['git', 'init', '-q', temp], check=True)
            payload = {'cwd': temp, 'tool_name': 'Bash', 'tool_input': {'command': 'git commit -m test'}}
            result = self.run_hook(payload, temp)
            self.assertEqual(result.returncode, 2)
            self.assertRegex(result.stderr, r'gitleaks|scanner|not installed|potential secret')

    def make_documents(self, temp):
        subprocess.run(['git', 'init', '-q', temp], check=True)
        subprocess.run(['git', 'config', 'user.name', 'Test Approver'], cwd=temp, check=True)
        folder = Path(temp) / 'docs/specs/refunds'
        folder.mkdir(parents=True)
        (folder / 'README.md').write_text('---\nstatus: specified\n---\n')
        (folder / 'plan.md').write_text('# Refund plan')
        (folder / 'spec.md').write_text('# Refund spec')
        return folder

    def test_codex_prompt_binds_current_document_and_git_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = self.make_documents(temp)
            env = {'PLUGIN_DATA': str(Path(temp) / 'plugin-data')}
            prompt = {'hook_event_name': 'UserPromptSubmit', 'session_id': 'a', 'cwd': temp,
                      'prompt': '$approve refunds --plan'}
            command = f'python3 "{PLUGIN}/scripts/aidlc.py" approve refunds --plan'
            payload = {'hook_event_name': 'PreToolUse', 'session_id': 'a', 'cwd': temp,
                       'tool_name': 'Bash', 'tool_input': {'command': command}}
            for change in ('plan', 'approver'):
                with self.subTest(change=change):
                    recorded = subprocess.run([sys.executable, PLUGIN / 'hooks/codex-approval.py'],
                                              input=json.dumps(prompt), text=True, capture_output=True,
                                              env={**os.environ, **env})
                    self.assertEqual(recorded.returncode, 0, recorded.stderr)
                    if change == 'plan':
                        (folder / 'plan.md').write_text('# Changed')
                    else:
                        subprocess.run(['git', 'config', 'user.name', 'Other'], cwd=temp, check=True)
                    self.assertEqual(self.run_hook(payload, temp, env).returncode, 2)

    def test_explicit_codex_approval_is_one_use_and_bound_to_exact_spec(self):
        with tempfile.TemporaryDirectory() as temp:
            self.make_documents(temp)
            data = Path(temp) / 'plugin-data'
            env = {'PLUGIN_DATA': str(data)}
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
            self.make_documents(temp)
            env = {'PLUGIN_DATA': str(Path(temp) / 'plugin-data')}
            prompt = {'hook_event_name': 'UserPromptSubmit', 'cwd': temp, 'session_id': 'session-2',
                      'prompt': '$approve refunds --plan'}
            recorded = subprocess.run([sys.executable, str(PLUGIN / 'hooks' / 'codex-approval.py')],
                                      input=json.dumps(prompt), text=True, capture_output=True, env={**os.environ, **env})
            self.assertEqual(recorded.returncode, 0, recorded.stderr)
            command = f'python3 "{PLUGIN}/scripts/aidlc.py" approve refunds --plan'
            result = self.run_hook({'hook_event_name': 'PreToolUse', 'session_id': 'session-2', 'cwd': temp,
                                    'tool_name': 'Bash', 'tool_input': {'command': command}}, temp, env)
            self.assertEqual(result.returncode, 0, result.stderr)


class CodexInstallationTest(unittest.TestCase):
    def test_cai_4_optional_rule_discovery_cannot_break_init(self):
        with tempfile.TemporaryDirectory() as temp:
            subprocess.run(['git', 'init', '-q', temp], check=True)
            repo = Path(temp)
            agents = repo / 'AGENTS.md'
            original = b'\xffinvalid'
            agents.write_bytes(original)
            command = [sys.executable, PLUGIN / 'scripts/aidlc.py']
            result = subprocess.run([*command, 'init', 'orders', '--key', 'ORD'], cwd=temp,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('WARN cannot read optional AGENTS.md', result.stdout)
            self.assertTrue((repo / 'docs/specs/orders/spec.md').is_file())
            self.assertEqual(subprocess.run([*command, 'rules', 'init', '--runtime', 'codex'],
                                            cwd=temp, capture_output=True).returncode, 2)
            self.assertEqual(agents.read_bytes(), original)

    def test_fmt_4_rule_sync_preserves_team_bytes_and_rejects_ambiguous_markers(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            subprocess.run(['git', 'init', '-q', temp], check=True)
            agents = repo / 'AGENTS.md'
            original = b'# Team\r\n\r\nTeam policy.  \r\n \t'
            suffix = b'\r\n## Notes\r\nKeep this line.  \r\n'
            agents.write_bytes(original)

            def rules(action):
                return subprocess.run([sys.executable, PLUGIN / 'scripts/aidlc.py', 'rules', action,
                                       '--runtime', 'codex', '--repo', temp], capture_output=True)

            self.assertEqual(rules('init').returncode, 0)
            generated = agents.read_bytes()
            self.assertTrue(generated.startswith(original))
            self.assertIn(b'$approve', generated)
            agents.write_bytes(generated.replace(b'### Authority', b'### stale') + suffix)
            copy = repo / '.codex/rules/aegisops-authority.md'
            expected = copy.read_bytes()
            copy.write_text('stale')
            synced = rules('sync')
            self.assertEqual(synced.returncode, 0)
            self.assertEqual(copy.read_bytes(), expected)
            self.assertIn(b'.codex/rules/aegisops-*.md', synced.stdout)
            self.assertEqual(agents.read_bytes(), generated + suffix)
            ambiguous = generated + suffix + generated
            agents.write_bytes(ambiguous)
            self.assertEqual(rules('sync').returncode, 2)
            self.assertEqual(agents.read_bytes(), ambiguous)

    def test_fmt_4_rule_sync_refuses_marker_examples_before_writing(self):
        begin = '<!-- BEGIN AegisOps-Harness managed Codex rules -->'
        end = '<!-- END AegisOps-Harness managed Codex rules -->'
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            subprocess.run(['git', 'init', '-q', temp], check=True)
            agents = repo / 'AGENTS.md'
            for text in (f'Use {begin} here.\nTeam guidance.\nThen add {end}.',
                         f'~~~md\n{begin}\nKeep this example\n{end}\n~~~',
                         f'````md\n```\n{begin}\nKeep this example\n{end}\n````'):
                for action in ('sync', 'init'):
                    with self.subTest(action=action, text=text):
                        agents.write_text(text)
                        result = subprocess.run([sys.executable, PLUGIN / 'scripts/aidlc.py', 'rules', action,
                                                 '--runtime', 'codex', '--repo', temp], capture_output=True)
                        self.assertEqual(agents.read_text(), text)
                        self.assertEqual(result.returncode, 2)
                        self.assertFalse((repo / '.codex').exists())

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
            self.assertIn('\n### Authority\n', generated)
            self.assertNotIn('\n# Authority\n', generated)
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


class ReadOnlyReviewerTest(unittest.TestCase):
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
                            'out.write_text("## Checklist\\n- acceptance: pass — test_payment\\n'
                            '- standards: pass — api.py:7\\n- tests: pass — test_payment\\n'
                            '- security: n.a. — internal refactor\\n## Findings\\nNo findings.\\nVerdict: APPROVE\\n")\n')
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
