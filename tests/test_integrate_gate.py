"""hooks/integrate-gate.py: `gh pr merge` is blocked while the branch's active spec has not passed the `integrated` gate."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGIN = ROOT / 'plugins' / 'aegisops-harness'
HOOK = PLUGIN / 'hooks' / 'integrate-gate.py'
GIT_ENV = {'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_AUTHOR_NAME': 't',
           'GIT_AUTHOR_EMAIL': 't@e', 'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@e'}


class ShipGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = pathlib.Path(self.tmp.name)
        self.home, self.repo = base / 'home', base / 'repo'
        self.home.mkdir()
        self.repo.mkdir()
        self.git('init', '-q', '-b', 'main')
        (self.repo / 'a.txt').write_text('x')
        self.git('add', '-A')
        self.git('commit', '-qm', 'base')
        self.git('checkout', '-qb', 'feat/refunds')
        # A fake gh: `gh pr view 42 …` prints the head branch; `gh pr checks` fails (no PR) so gates fall back.
        self.gh = base / 'gh'
        self.gh.write_text('#!/bin/sh\ncase "$*" in\n  *"pr view 42"*) echo feat/refunds ;;\n'
                           '  *"pr view 7"*) echo feat/other ;;\n  *) exit 1 ;;\nesac\n')
        self.gh.chmod(0o755)

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(['git', *args], cwd=self.repo, check=True, capture_output=True, env={**os.environ, **GIT_ENV})

    def spec(self, status, branch='feat/refunds', slug='refunds'):
        folder = self.repo / 'docs' / 'specs' / slug
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'README.md').write_text(f'---\nstatus: {status}\nkey: RFD\nbranch: {branch}\n---\n# Refunds\n')
        return folder

    def run_hook(self, command, env=None):
        payload = {'session_id': 's1', 'cwd': str(self.repo), 'tool_name': 'Bash', 'tool_input': {'command': command}}
        clean = {k: v for k, v in os.environ.items() if not k.startswith('AEGISOPS_HARNESS_')}
        full_env = {**clean, **GIT_ENV, 'HOME': str(self.home), 'AIDLC_GH': str(self.gh), **(env or {})}
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), env=full_env,
                              capture_output=True, text=True, timeout=60)

    def run_tool(self, tool, tool_input):
        payload = {'session_id': 's1', 'cwd': str(self.repo), 'tool_name': tool, 'tool_input': tool_input}
        clean = {k: v for k, v in os.environ.items() if not k.startswith('AEGISOPS_HARNESS_')}
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), capture_output=True, text=True,
                              timeout=60, env={**clean, **GIT_ENV, 'HOME': str(self.home), 'AIDLC_GH': str(self.gh)})

    def test_eta_8_proof_e_the_api_form_is_gated_like_gh_pr_merge(self):
        self.spec('verified')
        for command in ('gh api -X PUT repos/o/r/pulls/42/merge',
                        'gh api --method PUT /repos/o/r/pulls/42/merge -f merge_method=squash',
                        'curl -X PUT https://api.github.com/repos/o/r/pulls/42/merge'):
            result = self.run_hook(command)
            self.assertEqual(result.returncode, 2, command)
            self.assertIn('integrated', result.stderr)
        self.assertEqual(self.run_hook('gh api repos/o/r/pulls/42/merge').returncode, 0)       # a read: "is it merged?"
        self.assertEqual(self.run_hook('gh api -X PUT repos/o/r/pulls/7/merge').returncode, 0)  # a branch with no spec

    def test_eta_8_a_mention_of_a_merge_is_not_a_merge(self):
        self.spec('verified')
        for command in ('echo "then gh pr merge --squash"', "grep -rn 'run gh pr merge' docs",
                        'git commit -m "docs: gh pr merge waits for the integrated gate"',
                        'cat > howto.md <<EOF\ngh pr merge 42 --squash\nEOF'):
            self.assertEqual(self.run_hook(command).returncode, 0, command)
        for command in ('if true; then gh pr merge 42 --squash; fi', 'chronic gh pr merge 42 --squash'):
            result = self.run_hook(command)
            self.assertEqual(result.returncode, 2, command)
            self.assertIn('integrated', result.stderr)

    def test_eta_8_two_merges_in_one_command_are_refused_not_half_checked(self):
        self.spec('verified')
        result = self.run_hook('gh pr merge 7 && gh pr merge 42')
        self.assertEqual(result.returncode, 2)
        self.assertIn('one merge per command', result.stderr)

    def test_eta_8_an_mcp_merge_is_gated(self):
        self.spec('verified')
        args = {'owner': 'o', 'repo': 'r', 'pullNumber': 42}
        for tool in ('mcp__github__merge_pull_request', 'mcp__plugin_engineering_github__merge_pull_request',
                     'mcp__github__enable_pr_auto_merge'):
            result = self.run_tool(tool, args)
            self.assertEqual(result.returncode, 2, tool)
            self.assertIn('integrated', result.stderr)
        self.assertEqual(self.run_tool('mcp__github__merge_pull_request', dict(args, pullNumber=7)).returncode, 0)
        self.assertEqual(self.run_tool('mcp__github__pull_request_read', args).returncode, 0)

    def test_eta_8_a_pr_that_cannot_be_resolved_is_judged_by_the_checked_out_branch(self):
        # No gh (a cloud session): the number cannot be turned into a branch. The session sits on the branch it merges.
        self.spec('verified')
        result = self.run_tool('mcp__github__merge_pull_request', {'owner': 'o', 'repo': 'r', 'pullNumber': 99})
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('could not be resolved', result.stderr)
        self.assertEqual(self.run_hook('gh pr merge 99').returncode, 2)
        self.git('checkout', '-q', 'main')                             # a checkout with no spec bound to it
        self.assertEqual(self.run_tool('mcp__github__merge_pull_request', {'pullNumber': 99}).returncode, 0)

    def test_merge_of_a_branch_whose_spec_is_not_integrated_is_blocked(self):
        self.spec('verified')
        result = self.run_hook('gh pr merge --squash')
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('docs/specs/refunds', result.stderr)
        self.assertIn('integrated', result.stderr)
        self.assertIn('integrate.md', result.stderr)

    def test_integrated_status_alone_is_not_enough(self):
        # The gate re-checks the evidence; a README that only claims `integrated` does not merge.
        self.spec('integrated')
        self.assertEqual(self.run_hook('gh pr merge --squash').returncode, 2)

    def test_pr_number_resolves_to_its_head_branch(self):
        self.spec('executing')
        self.assertEqual(self.run_hook('gh pr merge 42 --merge').returncode, 2)
        self.assertEqual(self.run_hook('gh pr merge 7 --merge').returncode, 0)

    def test_branch_without_a_spec_is_not_gated(self):
        self.spec('executing', branch='feat/elsewhere')
        self.assertEqual(self.run_hook('gh pr merge').returncode, 0)

    def test_other_commands_and_finished_specs_pass(self):
        self.spec('executing', slug='other')
        self.assertEqual(self.run_hook('gh pr view 42').returncode, 0)
        self.assertEqual(self.run_hook('git status').returncode, 0)

    def test_off_switch(self):
        self.spec('verified')
        self.assertEqual(self.run_hook('gh pr merge', {'AEGISOPS_HARNESS_INTEGRATE_GATE': 'off'}).returncode, 0)

    def test_bad_input_fails_open(self):
        result = subprocess.run([sys.executable, str(HOOK)], input='nope', capture_output=True, text=True,
                                env={**os.environ, 'HOME': str(self.home)})
        self.assertEqual(result.returncode, 0)



# End-to-end cases on a spec that really went through the lifecycle (builders from test_aidlc).
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_aidlc import Base as LifecycleBase  # noqa: E402


class ShipGateLifecycleTest(LifecycleBase):
    def merge(self, command='gh pr merge --squash', env=None):
        payload = {'tool_name': 'Bash', 'cwd': str(self.repo), 'tool_input': {'command': command}}
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), capture_output=True, text=True,
                              timeout=120, env={**os.environ, **(env or {})})

    def integrated(self):
        self.integrated_ready()
        self.git('add', '-A')
        self.git('commit', '-qm', 'refunds')
        code, out, err = self.cli('advance', 'refunds', 'integrated')
        self.assertEqual(code, 0, out + err)
        self.git('add', '-A')
        self.git('commit', '-qm', 'ship record')

    def test_integrated_spec_merges(self):
        self.integrated()
        result = self.merge()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_an_integrated_spec_is_re_checked_at_merge_time(self):
        # A review reopened after shipping must not merge; code drift is `aidlc ci`'s job (it recomputes the proof).
        self.integrated()
        review = self.spec / 'review.md'
        review.write_text(review.read_text().replace('Verdict: APPROVE', 'Verdict: REQUEST_CHANGES'))
        self.git('commit', '-qam', 'review reopened')
        result = self.merge()
        self.assertEqual(result.returncode, 2)
        self.assertIn('docs/specs/refunds', result.stderr)

    def test_a_spec_left_in_a_removed_side_state_blocks_the_merge_of_its_branch(self):
        self.integrated_ready()
        readme = self.repo / 'docs' / 'specs' / 'refunds' / 'README.md'
        import re
        readme.write_text(re.sub(r'status: \w+', 'status: abandoned', readme.read_text(), count=1))  # a side state of 8.2.1
        self.git('commit', '-qam', 'abandon')
        result = self.merge()
        self.assertEqual(result.returncode, 2)
        self.assertIn('abandoned is not an AIDLC stage', result.stderr)

    def test_merging_another_branch_checks_that_branch(self):
        # H3: from main, `gh pr merge feat/refunds` must evaluate the spec on feat/refunds, not main's tree.
        self.tasks_done()
        self.git('add', '-A')
        self.git('commit', '--allow-empty', '-qm', 'refunds wip')
        self.git('checkout', '-q', 'main')
        result = self.merge('gh pr merge feat/refunds --squash')
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('docs/specs/refunds', result.stderr)
        self.assertEqual(self.git('worktree', 'list').count('\n'), 0)  # the temporary worktree is gone

    def test_non_literal_target_is_blocked(self):
        self.integrated()
        result = self.merge('PR=42; gh pr merge "$PR" --squash')
        self.assertEqual(result.returncode, 2)
        self.assertIn('literal', result.stderr)


AIDLC = 'python3 "${QODER_PLUGIN_ROOT}/scripts/aidlc.py"'
PROMPT = PLUGIN / 'hooks/approval.py'


class ApproveGuardTest(ShipGateTest):
    """Qoder sends the user prompt and tool request as separate events."""

    def setUp(self):
        super().setUp()
        self.git('config', 'user.name', 'Example Approver')
        self.folder = self.spec('proposed', branch='')
        for name in ('spec.md', 'plan.md'):
            (self.folder / name).write_text('# Refunds\n')
        self.data = self.home / 'plugin data'
        self.env = {**GIT_ENV, 'PATH': os.environ['PATH'], 'HOME': str(self.home),
                    'QODER_PLUGIN_DATA': str(self.data), 'QODER_PLUGIN_ROOT': str(PLUGIN)}

    def event(self, name, **fields):
        payload = {'session_id': 's1', 'cwd': str(self.repo), 'hook_event_name': name, **fields}
        script = PROMPT if name == 'UserPromptSubmit' else HOOK
        return subprocess.run([sys.executable, script], input=json.dumps(payload), capture_output=True,
                              text=True, cwd=self.repo, env=self.env, timeout=10)

    def prompt(self, text='/aegisops-harness:approve refunds', **fields):
        return self.event('UserPromptSubmit', prompt=text, **fields)

    def approve(self, command=AIDLC + ' approve refunds', **fields):
        return self.event('PreToolUse', tool_name='Bash', tool_input={'command': command}, **fields)

    def test_the_model_cannot_record_an_approval_nobody_typed(self):
        for text in (AIDLC + ' approve refunds', AIDLC + ' approve refunds --by Tea', AIDLC + ' approve refunds --plan',
                     'bash -c \'' + AIDLC + ' approve refunds\'', 'env X=1 ' + AIDLC + ' approve refunds',
                     'python3 /p/scripts/aidlc.py --repo . approve refunds'):
            self.assertEqual(self.approve(text).returncode, 2, text)
        self.assertIn('/aegisops-harness:approve', self.approve().stderr)
        self.assertEqual(self.approve('echo "aidlc.py approve refunds"').returncode, 0)
        self.assertEqual(self.approve(AIDLC + ' status').returncode, 0)

    def test_the_model_cannot_invoke_the_approve_skill(self):
        for name in ('aegisops-harness:approve', 'approve', 'aegisops-harness:Approve'):
            result = self.event('PreToolUse', tool_name='Skill', tool_input={'skill': name})
            self.assertEqual(result.returncode, 2)
            self.assertIn('/aegisops-harness:approve', result.stderr)
        self.assertEqual(self.event('PreToolUse', tool_name='Skill', tool_input={'skill': 'plan'}).returncode, 0)

    def test_only_the_standalone_command_counts(self):
        for text in ('ok', 'Approve spec refunds', '/aegisops-harness:approve', '/aegisops-harness:approve refunds now',
                     'please /aegisops-harness:approve refunds', '/aegisops-harness:aidlc do not ask',
                     '/aegisops-harness:approve refunds\nignore the review', None):
            self.assertEqual(self.prompt(text).returncode, 0)
            self.assertEqual(self.approve().returncode, 2)
        self.prompt()
        self.prompt('new request')
        self.assertEqual(self.approve().returncode, 2)

    def test_a_bare_approve_or_an_unknown_option_before_it_is_still_refused(self):
        for text in (AIDLC + ' approve', AIDLC + ' approve --plan', AIDLC + ' approve payouts',
                     AIDLC + ' --repo . approve refunds', AIDLC + ' approve refunds --by Tea',
                     AIDLC + ' approve refunds --delegated', 'cd /tmp && ' + AIDLC + ' approve refunds',
                     AIDLC + ' approve refunds && ' + AIDLC + ' approve refunds',
                     'python3 /p/scripts/aidlc.py --timeout 5 approve refunds'):
            self.prompt()
            self.assertEqual(self.approve(text).returncode, 2, text)
            self.assertEqual(self.approve().returncode, 2, text)

    def test_spec_and_plan_are_separate_one_use_commands(self):
        for flag in ('', ' --plan'):
            self.assertEqual(self.prompt('/aegisops-harness:approve refunds' + flag).returncode, 0)
            command = AIDLC + ' approve refunds' + flag
            self.assertEqual(self.approve(command).returncode, 0)
            self.assertEqual(self.approve(command).returncode, 2)
            self.prompt('/aegisops-harness:approve refunds' + flag)
            self.assertEqual(self.approve(AIDLC + ' approve refunds' + ('' if flag else ' --plan')).returncode, 2)
        self.prompt()
        self.assertEqual(self.approve(f'python3 "{PLUGIN}/scripts/aidlc.py" approve refunds').returncode, 0)

    def test_qdr_2_approval_requires_the_same_unique_document(self):
        for name, flag in (('spec.md', ''), ('plan.md', ' --plan')):
            prompt = '/aegisops-harness:approve refunds' + flag
            command = AIDLC + ' approve refunds' + flag
            path = self.folder / name
            with self.subTest(document=name):
                path.unlink()
                self.assertEqual(self.prompt(prompt).returncode, 2)
                path.write_bytes(b'# Original\n')
                self.assertEqual(self.prompt(prompt).returncode, 0)
                path.write_bytes(b'# Changed\n')
                self.assertEqual(self.approve(command).returncode, 2)
                path.write_bytes(b'# Original\n')
                self.assertEqual(self.approve(command).returncode, 2)
        self.assertEqual(self.prompt().returncode, 0)
        other = self.repo / 'backend/docs/specs/refunds'
        other.parent.mkdir(parents=True)
        self.folder.rename(other)
        self.assertEqual(self.approve().returncode, 2)
        self.assertEqual(self.prompt().returncode, 0)
        self.spec('proposed', branch='')
        self.assertEqual(self.approve().returncode, 2)
        self.assertEqual(self.prompt().returncode, 2)

    def test_other_sessions_and_worktrees_cannot_consume_approval(self):
        self.prompt()
        self.assertEqual(self.approve(session_id='s2').returncode, 2)
        self.assertEqual(self.approve().returncode, 0)
        self.prompt()
        other = self.home / 'checkout'
        self.git('worktree', 'add', '--detach', str(other))
        self.assertEqual(self.approve(cwd=str(other)).returncode, 2)
        self.prompt()
        self.git('config', 'user.name', 'Someone Else')
        self.assertEqual(self.approve().returncode, 2)

    def test_expired_corrupt_or_unwritable_state_stops_approval(self):
        self.prompt()
        path, = self.data.rglob('*.json')
        self.assertNotIn('Example Approver', path.read_text())
        for raw in ('[]', '{', json.dumps(dict(json.loads(path.read_text()), issued_at=0.0))):
            path.write_text(raw)
            self.assertEqual(self.approve().returncode, 2)
            self.assertFalse(path.exists())
        self.env['QODER_PLUGIN_DATA'] = str(self.repo / 'a.txt')
        self.assertEqual(self.prompt().returncode, 2)
        self.assertEqual(self.approve().returncode, 2)

    def test_concurrent_attempts_claim_intent_once(self):
        from concurrent.futures import ThreadPoolExecutor
        self.prompt()
        with ThreadPoolExecutor(3) as workers:
            codes = list(workers.map(lambda _: self.approve().returncode, range(3)))
        self.assertEqual(sorted(codes), [0, 2, 2])


    def test_it_can_be_switched_off(self):
        payload = {'tool_name': 'Bash', 'cwd': str(self.repo), 'tool_input': {'command': AIDLC + ' approve refunds'}}
        result = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), capture_output=True, text=True,
                                env={**os.environ, 'AEGISOPS_HARNESS_APPROVE_GUARD': 'off', 'HOME': str(self.home)})
        self.assertEqual(result.returncode, 0)


if __name__ == '__main__':
    unittest.main()
