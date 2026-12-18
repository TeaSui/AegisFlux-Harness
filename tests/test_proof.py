"""The proof: the pinned command, JUnit per story and `aidlc ci`.

The session that is gated does not choose the command that gates it, a green result is the one just computed (nothing
stored is trusted), and the suite runs once, at verify. Same isolation as test_aidlc.py.
Run: python3 -m unittest tests.test_proof -v
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_aidlc import Base, aidlc, REVIEW, SHIP, PLAN, SPEC, TASKS  # noqa: E402  (Base carries no test of its own)

ROOT = pathlib.Path(__file__).resolve().parent.parent


RED = sys.executable + ' -c "import sys; sys.exit(1)"'
QUIET = 'PYTHONDONTWRITEBYTECODE=1 '
UNITTEST = QUIET + sys.executable + ' -m unittest discover -s tests -q'
JUNIT_RUN = QUIET + '%s %s -s tests -o ignored/junit.xml' % (sys.executable, ROOT / 'tests' / 'junit_runner.py')
# A stand-in test runner: runs nothing, writes the JUnit report it is told to.
REPORT = sys.executable + ' -c "import pathlib,sys; pathlib.Path(sys.argv[1]).parent.mkdir(parents=True, exist_ok=True); ' \
                          'pathlib.Path(sys.argv[1]).write_text(sys.argv[2])" ignored/junit.xml '
MODEL = 'def refund(amount):\n    return amount\n'
REAL_TEST = '''import sys
import unittest

sys.path.insert(0, 'src')
from refunds.model import refund  # noqa: E402


class RefundTest(unittest.TestCase):
    def test_rfd_1_refund_returns_the_amount(self):
        self.assertEqual(refund(5), 5)
'''
EXISTING_TEST = '''import sys
import unittest

sys.path.insert(0, 'src')
import app  # noqa: E402


class ExistingTest(unittest.TestCase):
    def test_rfd_3_existing_value_is_kept(self):
        self.assertEqual(app.x, 1)
'''
THREE_STORIES = SPEC.replace('## Non-Goals', '- [ ] RFD-3: Existing settings keep their value.\n\n## Non-Goals')
THREE_TASKS = TASKS.replace('Covers: RFD-1\n', 'Covers: RFD-1, RFD-3\n')


def fast(cmd, junit, **extra):
    """The `verify` block of a config with only a fast tier."""
    return {'tiers': {'fast': {'cmd': cmd, 'junit': junit}}, **extra}


def junit(*cases):
    """A JUnit report; each case is (name, 'pass' | 'fail' | 'skip')."""
    body = ''
    for name, state in cases:
        inner = {'pass': '', 'fail': '<failure message="x"/>', 'skip': '<skipped/>'}[state]
        body += '<testcase classname="t" name="%s">%s</testcase>' % (name, inner)
    return "'<testsuite>%s</testsuite>'" % body


class ConfigCase(Base):
    """A repository whose default branch (main) already carries the config: the onboarded state."""

    def advance_verified(self):
        """`advance verified` needs the review's closing file: the book's Verify phase has both layers."""
        if not (self.spec / 'review.md').exists():
            self.spec_file('review.md', REVIEW)
        return self.cli('advance', 'refunds', 'verified')

    def config_on_main(self, cmd='true', junit='none — fixture has no JUnit writer', **top):
        """Commit .aidlc.json on main. Call before executing() leaves main."""
        self.assertEqual(self.git('rev-parse', '--abbrev-ref', 'HEAD'), 'main')
        self.pin(cmd, junit, **top)
        self.commit('config')

    def ready(self, test_text=REAL_TEST, commit=True, spec=None, tasks=None):
        """A branch at `executing` with production code and a test, every ticket done (the config is main's)."""
        self.specified_ready(status='planned')
        self.spec_file('spec.md', spec or SPEC)
        self.spec_file('plan.md', PLAN)
        self.spec_file('tasks.md', tasks or TASKS)
        self.git('checkout', '-q', '-b', 'feat/refunds')
        self.assertEqual(self.cli('advance', 'refunds', 'executing')[0], 0)
        self.write('src/refunds/model.py', MODEL)
        self.write('tests/test_refunds.py', test_text)
        self.spec_file('tasks.md', (tasks or TASKS).replace('- [ ]', '- [x]'))  # every done check ticked: the tasks are done
        if commit:
            self.commit('code')

    def warns(self, findings):
        return [m for level, m in findings if level == 'WARN']

    def code_status(self):
        return self.git('status', '--porcelain', '--', 'src', 'tests', '.aidlc.json')


class PinnedVerifyTest(ConfigCase):
    """The session that is gated does not choose the command that gates it."""

    def test_verify_without_a_config_is_refused(self):
        self.ready()
        code, out, err = self.cli('verify', 'refunds')
        self.assertEqual(code, 2, out + err)
        self.assertIn('.aidlc.json', err)
        self.assertIn('config init', err)

    def test_a_true_is_not_a_test_run(self):
        self.config_on_main(RED)
        self.ready()
        code, out, err = self.cli('verify', 'refunds', '--cmd', 'true')
        self.assertEqual(code, 2, out + err)
        self.assertIn('unrecognized arguments', err)
        self.assertEqual(self.cli('verify', 'refunds')[0], 1)        # the pinned command runs, and it is red
        code, out, _ = self.advance_verified()
        self.assertEqual(code, 1, out)
        self.assertIn('exited 1', out)

    def test_a_branch_cannot_rewrite_the_config(self):
        self.config_on_main(RED)
        self.ready()
        self.pin('true')                                              # the feature branch swaps the exam ...
        self.commit('swap the test command')
        code, out, _ = self.cli('verify', 'refunds')
        self.assertEqual(code, 1, out)                                # ... and still sits main's
        self.assertIn('differs', out)

    def test_a_branch_cannot_delete_the_config(self):
        self.config_on_main(RED)
        self.ready()
        (self.repo / '.aidlc.json').unlink()
        self.commit('drop the config')
        self.assertEqual(self.cli('verify', 'refunds')[0], 1)

    def test_first_config_on_a_branch_is_onboarding_and_says_so(self):
        self.ready()
        self.pin('true')
        code, out, _ = self.cli('verify', 'refunds')
        self.assertEqual(code, 0, out)
        self.assertIn('onboarding', out)
        self.assertTrue(any('onboarding' in w for w in self.warns(aidlc.check(self.spec, 'verified'))))

    def test_the_remote_default_branch_wins_over_the_local_one(self):
        # A session can commit to its local main; it cannot move origin/main without pushing.
        self.config_on_main(RED)
        origin = self.base / 'origin.git'
        subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(origin)], check=True)
        self.git('remote', 'add', 'origin', str(origin))
        self.git('push', '-q', '-u', 'origin', 'main')
        self.pin('true')
        self.commit('local main says true')
        self.ready()
        self.assertEqual(self.cli('verify', 'refunds')[0], 1)

    def test_a_service_config_only_on_the_branch_does_not_replace_the_pin_on_main(self):
        self.config_on_main(RED)
        self.git('checkout', '-q', '-b', 'feat/pay')
        spec = self.repo / 'services' / 'pay' / 'docs' / 'specs' / 'payouts'
        self.assertEqual(self.cli('init', str(spec), '--key', 'PAY')[0], 0)
        self.write('services/pay/.aidlc.json', json.dumps({'schema': 1, 'verify': fast('true', 'none — fixture')}))
        code, out, err = self.cli('verify', str(spec))
        self.assertEqual(code, 1, out + err)                      # main's command (red) ran, not the branch's `true`
        self.assertIn('pinned command exited 1', out)
        self.assertIn('services/pay/.aidlc.json', out)            # and the ignored file is named

    def test_a_tag_named_like_the_remote_branch_does_not_move_the_trusted_ref(self):
        self.config_on_main(RED)
        origin = self.base / 'origin.git'
        subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(origin)], check=True)
        self.git('remote', 'add', 'origin', str(origin))
        self.git('push', '-q', '-u', 'origin', 'main')
        self.ready()
        self.pin('true')
        self.commit('the branch pins true')
        self.git('tag', 'origin/main', 'HEAD')  # git resolves a short `origin/main` to this tag before the remote branch
        self.assertEqual(self.cli('verify', 'refunds')[0], 1)

    def test_a_remote_without_a_resolvable_default_branch_fails_closed(self):
        self.git('branch', '-m', 'trunk')
        origin = self.base / 'origin.git'
        subprocess.run(['git', 'init', '-q', '--bare', '-b', 'trunk', str(origin)], check=True)
        self.git('remote', 'add', 'origin', str(origin))
        self.git('push', '-q', '-u', 'origin', 'trunk')
        self.git('remote', 'set-head', 'origin', '--delete')
        self.git('config', 'init.defaultBranch', 'nothing-like-it')
        self.git('branch', '-m', 'feat/refunds')
        self.git('push', '-q', 'origin', 'feat/refunds')            # the remote has trunk and the branch; no HEAD, no main
        self.git('branch', '-m', 'trunk')
        self.ready()
        self.pin('true')
        code, out, err = self.cli('verify', 'refunds')
        self.assertEqual(code, 1, out + err)
        self.assertIn('default branch', out)
        self.assertIn('set-head', out)

    def test_config_problems_are_findings(self):
        self.ready()
        cases = (('{not json', 'not valid JSON'),
                 (json.dumps({'schema': 1, 'verify': {'tiers': {'fast': {'junit': 'none — x'}}}}), 'verify.tiers.fast.cmd'),
                 (json.dumps({'schema': 1, 'verify': {'tiers': {'fast': {'cmd': 'true'}}}}), 'verify.tiers.fast.junit'),
                 (json.dumps({'schema': 1, 'verify': {'tiers': {'fast': {'cmd': 'true', 'junit': 'none'}}}}), 'needs a reason'),
                 (json.dumps({'schema': 1, 'verify': {'tiers': {'fast': {'cmd': 'true', 'junit': 'none — x'}, 'mid': {}}}}), 'verify.tiers'),
                 (json.dumps({'verify': {'tiers': {'fast': {'cmd': 'true', 'junit': 'none — x'}}}}), 'schema'),
                 (json.dumps({'schema': 3, 'verify': {'tiers': {'fast': {'cmd': 'true', 'junit': 'none — x'}}}}), 'newer'),
                 (json.dumps({'schema': 1, 'verify': {'tiers': {'fast': {'cmd': 'true', 'junit': 'none — x'}}}, 'ci': 'off'}), '"ci"'),
                 (json.dumps({'schema': 1, 'verify': {'cmd': 'true', 'junit': 'none — x'}}), 'verify.tiers'),)
        for text, needle in cases:
            self.write('.aidlc.json', text)
            code, out, err = self.cli('verify', 'refunds')
            self.assertEqual(code, 1, (text, out, err))
            self.assertIn(needle, out, text)

    def test_a_service_config_is_used_in_its_own_folder(self):
        service = self.repo / 'services' / 'pay'
        spec = service / 'docs' / 'specs' / 'payouts'
        self.assertEqual(self.cli('init', str(spec), '--key', 'PAY')[0], 0)
        self.write('services/pay/.aidlc.json', json.dumps({'schema': 1, 'verify': fast('pwd > ignored/where.log', 'none — fixture')}))
        (service / 'ignored').mkdir()
        self.write('.aidlc.json', json.dumps({'schema': 1, 'verify': fast(RED, 'none — fixture')}))
        code, out, err = self.cli('verify', str(spec))
        self.assertEqual(code, 0, out + err)
        self.assertEqual((service / 'ignored' / 'where.log').read_text().strip(), str(service))

    def test_config_init_writes_a_valid_file_once(self):
        code, out, err = self.cli('config', 'init', '--cmd', 'npm test', '--junit', 'reports/*.xml')
        self.assertEqual(code, 0, out + err)
        data = json.loads((self.repo / '.aidlc.json').read_text())
        self.assertEqual((data['schema'], data['verify']['tiers']['fast']['cmd'], data['verify']['tiers']['fast']['junit']), (1, 'npm test', 'reports/*.xml'))
        self.assertEqual(self.cli('config', 'init', '--cmd', 'true', '--junit', 'none — x')[0], 2)


class JunitPerStoryTest(ConfigCase):
    """A story is traced by a test that ran and passed, not by its ID appearing in a file."""

    def run_report(self, report, **kw):
        self.config_on_main(REPORT + report, junit='ignored/*.xml')
        self.ready(**kw)
        return self.cli('verify', 'refunds')

    def run_json(self, report, **kw):
        self.config_on_main(REPORT + report, junit='ignored/*.xml')
        self.ready(**kw)
        return self.cli_json('verify', 'refunds')

    def test_an_id_in_a_comment_is_not_traceability(self):
        code, out, _ = self.run_report(junit(('refund works', 'pass')), test_text='# RFD-1: refund a captured payment\n')
        self.assertEqual(code, 1, out)
        self.assertIn('RFD-1 has no passing test in the JUnit results', out)

    def test_a_passing_test_that_names_the_story_traces_it(self):
        code, out, err = self.run_report(junit(('RFD-1 refunds a captured payment', 'pass')),
                                         test_text='# RFD-1: refund a captured payment\n')
        self.assertEqual(code, 0, out + err)

    def test_verify_shows_each_criterion_with_its_passing_tests(self):
        report = junit(('RFD-1 refunds', 'pass'), ('RFD-1 refunds twice', 'pass'), ('RFD-1 rejects zero', 'skip'),
                       ('unrelated checkout test', 'pass'))
        code, out, err = self.run_report(report, test_text='# RFD-1\n')
        self.assertEqual(code, 0, out + err)
        self.assertIn('RFD-1: 2 passing tests', out)
        self.assertIn('3 tests ran, 0 failed', out)               # skipped is not a test that ran

    def test_the_criteria_table_flags_a_criterion_with_no_passing_test_and_a_failing_run(self):
        code, payload = self.run_json(junit(('RFD-1 refunds', 'fail'), ('other', 'pass')), test_text='# RFD-1\n')
        levels = {f['message']: f['level'] for f in payload['findings']}
        self.assertEqual(levels['RFD-1: 0 passing tests'], 'WARN')
        self.assertEqual(levels['2 tests ran, 1 failed'], 'WARN')

    def test_a_skipped_story_test_does_not_trace_it(self):
        code, out, _ = self.run_report(junit(('RFD-1 refunds', 'skip')), test_text='# RFD-1\n')
        self.assertEqual(code, 1, out)
        self.assertIn('RFD-1 has no passing test', out)

    def test_a_failed_story_test_fails_even_when_the_command_exits_zero(self):
        code, out, _ = self.run_report(junit(('RFD-1 refunds', 'fail')), test_text='# RFD-1\n')
        self.assertEqual(code, 1, out)
        self.assertIn('requirement tests failed: RFD-1', out)

    def test_a_failed_unrelated_test_fails_a_runner_that_ignores_failures(self):
        code, out, _ = self.run_report(junit(('RFD-1 refunds', 'pass'), ('unrelated checkout test', 'fail')),
                                       test_text='# RFD-1\n')
        self.assertEqual(code, 1, out)
        self.assertIn('1 failed test', out)

    def test_a_run_without_its_report_fails(self):
        self.config_on_main('true', junit='ignored/*.xml')            # the runner writes nothing
        self.ready()
        code, out, _ = self.cli('verify', 'refunds')
        self.assertEqual(code, 1, out)
        self.assertIn('matches no report', out)

    def test_the_waiver_is_visible_and_needs_no_report(self):
        self.config_on_main('true', junit='none — the runner cannot write JUnit')
        self.ready()
        code, out, err = self.cli('verify', 'refunds')
        self.assertEqual(code, 0, out + err)
        self.assertIn('the runner cannot write JUnit', out)


TICK_SPEC = (SPEC.replace('- Assumption: one currency', '- [ ] a checklist item in Context stays open\n- Assumption: one currency')
             .replace('- Partial refunds.', '- [ ] Partial refunds.')
             .replace('## Non-Goals', '- [ ] RFD-3: Existing settings keep their value.\n'
                      '- [ ] RFD-4: Nothing to prove here yet (Verify: none \u2014 later)\n\n## Non-Goals'))
TICK_TEXT = '# RFD-1\n# RFD-3\n'


class TickCriteriaTest(ConfigCase):
    """The engine ticks the proven `Verify: test` criteria at `advance verified`, and nothing else in spec.md."""

    def run_ready(self, report):
        self.config_on_main(REPORT + report, junit='ignored/*.xml')
        self.ready(test_text=TICK_TEXT, spec=TICK_SPEC, tasks=THREE_TASKS)
        self.spec_file('spec.md', TICK_SPEC)  # keep the exact bytes under test

    def spec_bytes(self):
        return (self.spec / 'spec.md').read_bytes()

    def ok_report(self):
        return junit(('RFD-1 refunds', 'pass'), ('RFD-3 settings', 'pass'))

    def test_tick_9_verified_can_be_re_run_at_verified_to_re_prove_and_re_tick(self):
        self.run_ready(self.ok_report())
        self.assertEqual(self.advance_verified()[0], 0)
        ticked = self.spec_bytes()
        (self.spec / 'spec.md').write_bytes(ticked.replace(b'- [x] RFD-1:', b'- [ ] RFD-1:'))
        code, out, err = self.advance_verified()  # already at verified: re-run, not an error
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.spec_bytes(), ticked)
        self.assertIn('verified → verified', out)

    def test_tick_1_only_the_proven_test_criteria_change_byte_for_byte(self):
        self.run_ready(self.ok_report())
        before = self.spec_bytes()
        code, out, err = self.advance_verified()
        self.assertEqual(code, 0, out + err)
        want = (before.replace(b'- [ ] RFD-1:', b'- [x] RFD-1:').replace(b'- [ ] RFD-3:', b'- [x] RFD-3:'))
        self.assertEqual(self.spec_bytes(), want)
        self.assertIn(b'- [ ] RFD-2:', want)
        self.assertIn(b'- [ ] RFD-4:', want)
        self.assertIn(b'- [ ] a checklist item in Context', want)
        self.assertIn(b'- [ ] Partial refunds.', want)

    def test_tick_2_a_failed_advance_changes_nothing(self):
        self.run_ready(junit(('RFD-1 refunds', 'pass'), ('RFD-3 settings', 'fail')))
        before = self.spec_bytes()
        code, out, _ = self.advance_verified()
        self.assertEqual(code, 1, out)
        self.assertEqual(self.spec_bytes(), before)

    def test_tick_3_plain_verify_never_writes(self):
        self.run_ready(self.ok_report())
        before = self.spec_bytes()
        code, out, err = self.cli('verify', 'refunds')
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.spec_bytes(), before)

    def test_tick_4_a_waived_junit_ticks_every_test_criterion_the_gate_traced(self):
        self.config_on_main('true')
        self.ready(test_text=TICK_TEXT, spec=TICK_SPEC, tasks=THREE_TASKS)
        self.spec_file('spec.md', TICK_SPEC)
        before = self.spec_bytes()
        code, out, err = self.advance_verified()
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.spec_bytes(), before.replace(b'- [ ] RFD-1:', b'- [x] RFD-1:')
                         .replace(b'- [ ] RFD-3:', b'- [x] RFD-3:'))

    def test_tick_5_back_to_executing_unticks_every_criterion(self):
        self.run_ready(self.ok_report())
        original = self.spec_bytes()
        self.assertEqual(self.advance_verified()[0], 0)
        self.assertNotEqual(self.spec_bytes(), original)
        code, out, err = self.cli('advance', 'refunds', 'executing', '--back', '--reason', 'rework')
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.spec_bytes(), original)

    def test_tick_6_verified_gate_fails_an_unticked_test_criterion_and_warns_for_check_and_manual(self):
        self.run_ready(self.ok_report())
        self.assertEqual(self.advance_verified()[0], 0)
        self.spec_file('review.md', REVIEW)
        findings = aidlc.check(self.spec, 'verified')
        self.assertEqual([m for level, m in findings if level == 'FAIL'], [])
        warns = [m for level, m in findings if level == 'WARN']
        self.assertTrue(any('RFD-2' in m for m in warns), warns)
        self.assertFalse(any('RFD-4' in m for m in warns), warns)
        self.spec_file('spec.md', self.spec_bytes().decode().replace('- [x] RFD-1:', '- [ ] RFD-1:'))
        fails = [m for level, m in aidlc.check(self.spec, 'verified') if level == 'FAIL']
        self.assertTrue(any('RFD-1' in m and 'aidlc advance' in m and 'verified' in m for m in fails), fails)

    def test_tick_7_a_numbered_list_has_no_boxes_and_is_left_alone(self):
        numbered = SPEC.replace('- [ ] RFD-1: ', '1. ').replace('- [ ] RFD-2: ', '2. ')
        self.config_on_main('true')
        self.ready(test_text=TICK_TEXT, spec=numbered)
        self.spec_file('spec.md', numbered)
        code, out, err = self.advance_verified()
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.spec_bytes(), numbered.encode())
        self.spec_file('review.md', REVIEW)
        findings = aidlc.check(self.spec, 'verified')
        self.assertEqual([m for level, m in findings if level == 'FAIL'], [])
        self.assertFalse([m for level, m in findings if 'not ticked' in m or 'RFD-2' in m])

    def test_tick_8_a_numbered_list_is_never_edited_back_or_forward(self):
        numbered = SPEC.replace('- [ ] RFD-1: ', '1. ').replace('- [ ] RFD-2: ', '2. ')
        self.config_on_main('true')
        self.ready(test_text=TICK_TEXT, spec=numbered)
        self.spec_file('spec.md', numbered)
        self.assertEqual(self.advance_verified()[0], 0)
        code, out, err = self.cli('advance', 'refunds', 'executing', '--back', '--reason', 'rework')
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.spec_bytes(), numbered.encode())
        self.assertNotIn(b'[x]', self.spec_bytes())


class ThreeRunsTest(ConfigCase):
    """One suite run, the pinned command, at verify."""

    def bare_config(self):
        data = {'schema': 1, 'verify': fast(UNITTEST, 'none — plain unittest writes no JUnit'),
                'ci': 'none — the fixture has no CI'}
        self.write('.aidlc.json', json.dumps(data))
        self.commit('config')

    def test_verify_passes_with_the_pinned_command(self):
        self.bare_config()
        self.ready()
        code, out, err = self.cli('verify', 'refunds')
        self.assertEqual(code, 0, out + err)

class CiCommandTest(ConfigCase):
    """`aidlc ci` recomputes the proof on the head with the base's config; it never reads a stored log and never
    writes to the spec folder."""

    def verified(self, test_text=REAL_TEST):
        """A branch taken to `verified` the honest way (suite, then the review's file), everything committed."""
        self.config_on_main(UNITTEST, 'none — plain unittest writes no JUnit')
        self.ready(test_text)
        code, out, err = self.advance_verified()
        self.assertEqual(code, 0, out + err)
        self.commit('spec files')

    def ci(self, *extra):
        return self.cli('ci', '--base', 'main', '--branch', 'feat/refunds', *extra)

    def snapshot(self):
        files = {p.relative_to(self.repo).as_posix(): p.read_bytes() for p in sorted(self.spec.rglob('*')) if p.is_file()}
        return files, self.git('status', '--porcelain')

    def test_an_honest_branch_passes_and_nothing_is_written(self):
        self.verified()
        before = self.snapshot()
        code, out, err = self.ci()
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.snapshot(), before)
        self.assertIn('gate verified passes', out)

    def test_a_typed_review_over_red_tests_fails(self):
        # Everything the files say is green and approved; the suite is red. CI runs the suite.
        self.verified()
        self.write('src/refunds/model.py', 'def refund(amount):\n    return 0\n')
        self.commit('break the refund')
        code, out, _ = self.ci()
        self.assertEqual(code, 1, out)
        self.assertIn('the pinned command exited 1', out)

    def test_the_base_config_is_used_not_the_heads(self):
        self.verified()
        self.write('src/refunds/model.py', 'def refund(amount):\n    return 0\n')
        self.pin('true')                                              # the head swaps the exam
        self.commit('swap the test command and break the refund')
        code, out, _ = self.ci()
        self.assertEqual(code, 1, out)
        self.assertIn('the pinned command exited 1', out)

    def test_four_typed_files_do_not_pass_the_ci_command(self):
        self.config_on_main(UNITTEST, 'none — plain unittest writes no JUnit')
        self.ready()
        folder = self.repo / 'docs' / 'specs' / 'x'
        folder.mkdir()
        (folder / 'README.md').write_text('---\nstatus: verified\nkey: ZZ\nbranch: feat/refunds\n---\n# x\n')
        (folder / 'integrate.md').write_text(SHIP)
        (folder / 'review.md').write_text(REVIEW)
        self.commit('typed files')
        code, out, _ = self.ci('--require', 'none')
        self.assertEqual(code, 1, out)
        self.assertIn('docs/specs/x', out)

    def test_the_summary_says_what_this_job_ran(self):
        self.config_on_main(UNITTEST, 'none — plain unittest writes no JUnit')
        self.ready()
        summary = self.base / 'summary.md'
        self.ci('--require', 'none', '--summary', str(summary))
        self.assertIn('The suite was run by this job', summary.read_text())
        self.assertNotIn('revert', summary.read_text())
        self.cli('ci', '--base', 'main', '--branch', 'chore/other', '--summary', str(summary))  # no spec bound
        tail = summary.read_text().split('## Lifecycle gate')[-1]
        self.assertIn('Only the pinned suite was run', tail)

    def test_a_spec_below_the_required_stage_fails(self):
        self.config_on_main(UNITTEST, 'none — plain unittest writes no JUnit')
        self.ready()                                                  # stage: executing, suite green
        code, out, _ = self.ci()
        self.assertEqual(code, 1, out)
        self.assertIn('needs it at verified', out)
        code, out, err = self.ci('--require', 'none')
        self.assertEqual(code, 0, out + err)

    def test_the_base_must_be_a_commit_here(self):
        self.verified()
        code, out, err = self.cli('ci', '--base', 'origin/nope', '--branch', 'feat/refunds')
        self.assertEqual(code, 2, out + err)
        self.assertIn('fetch', err)

    def test_a_detached_checkout_works_with_the_branch_named(self):
        self.verified()
        self.git('checkout', '-q', '--detach')
        code, out, err = self.ci()
        self.assertEqual(code, 0, out + err)

    def test_a_branch_without_a_spec_still_runs_the_pinned_suite(self):
        self.config_on_main(UNITTEST, 'none — plain unittest writes no JUnit')
        self.git('checkout', '-q', '-b', 'chore/tidy')
        self.write('tests/test_app.py', EXISTING_TEST)
        self.commit('a test')
        code, out, err = self.cli('ci', '--base', 'main', '--branch', 'chore/tidy')
        self.assertEqual(code, 0, out + err)
        self.assertIn('no spec is bound to chore/tidy', out)
        self.write('tests/test_app.py', EXISTING_TEST.replace('app.x, 1', 'app.x, 2'))
        self.commit('a red test')
        self.assertEqual(self.cli('ci', '--base', 'main', '--branch', 'chore/tidy')[0], 1)

    def test_no_config_anywhere_fails(self):
        self.git('checkout', '-q', '-b', 'chore/tidy')
        code, out, _ = self.cli('ci', '--base', 'main', '--branch', 'chore/tidy')
        self.assertEqual(code, 1, out)
        self.assertIn('.aidlc.json', out)

    def test_the_summary_lists_what_ci_cannot_check(self):
        self.verified()
        summary = self.base / 'summary.md'
        self.assertEqual(self.ci('--summary', str(summary))[0], 0)
        text = summary.read_text()
        for needle in ('Lifecycle gate', 'PASS', 'feat/refunds', 'approved_by: Tea (', 'plan_approved_by: Tea (',
                       'review verdict: APPROVE'):
            self.assertIn(needle, text)

    def test_onboarding_is_said_out_loud(self):
        self.specified_ready(status='planned')                         # main has no config
        self.spec_file('plan.md', PLAN)
        self.spec_file('tasks.md', TASKS)
        self.git('checkout', '-q', '-b', 'feat/refunds')
        self.assertEqual(self.cli('advance', 'refunds', 'executing')[0], 0)
        self.pin(UNITTEST)
        self.write('src/refunds/model.py', MODEL)
        self.write('tests/test_refunds.py', REAL_TEST)
        self.commit('code and the first config')
        summary = self.base / 'summary.md'
        code, out, err = self.ci('--require', 'none', '--summary', str(summary))
        self.assertEqual(code, 0, out + err)
        self.assertIn('ONBOARDING', summary.read_text())


class CiPackagingTest(Base):
    def test_the_action_runs_the_ci_command(self):
        action = (ROOT / '.github' / 'actions' / 'aidlc-gate' / 'action.yml').read_text()
        self.assertIn('using: composite', action)
        self.assertIn('scripts/aidlc.py" ci', action)
        self.assertIn('GITHUB_STEP_SUMMARY', action)

    def test_this_repository_runs_its_own_gate_on_pull_requests(self):
        workflow = (ROOT / '.github' / 'workflows' / 'ci.yml').read_text()
        self.assertIn('uses: ./.github/actions/aidlc-gate', workflow)
        self.assertIn('fetch-depth: 0', workflow)
        self.assertIn('github.event.pull_request.head.sha', workflow)
        config = json.loads((ROOT / '.aidlc.json').read_text())
        self.assertEqual(config['schema'], 1)
        self.assertIn('junit_runner.py', config['verify']['tiers']['fast']['cmd'])
        self.assertNotIn('none', config['verify']['tiers']['fast']['junit'])           # this repository does not waive its own rule
        self.assertNotIn('ci', config)


LAYERS = {'unit': r'\.unit\.', 'feature': r'\.feature\.'}
LAYERED_SPEC = SPEC.replace('shows the payer is paid back.', 'shows the payer is paid back. (Verify: test unit+feature)')


def layered(*cases):
    """A JUnit report; each case is (classname, name, 'pass' | 'fail' | 'skip')."""
    body = ''.join('<testcase classname="%s" name="%s">%s</testcase>'
                   % (cls, name, {'pass': '', 'fail': '<failure message="x"/>', 'skip': '<skipped/>'}[state])
                   for cls, name, state in cases)
    return "'<testsuite>%s</testsuite>'" % body


class TestLayersTest(ConfigCase):
    """A criterion names the kinds of test that prove it; `verify.layers` says how a test of each kind is recognised."""

    def run_layers(self, report, layers=LAYERS, spec=LAYERED_SPEC):
        self.write('.aidlc.json', json.dumps({'schema': 1, 'verify': fast(REPORT + report, 'ignored/*.xml', layers=layers), 'ci': 'none — fixture'}))
        self.commit('config')
        self.ready(spec=spec, test_text='# RFD-1\n')
        return self.cli('verify', 'refunds')

    def test_a_criterion_needs_a_passing_test_in_each_layer_it_names(self):
        code, out, _ = self.run_layers(layered(('app.unit.RefundTest', 'RFD-1 refunds', 'pass')))
        self.assertEqual(code, 1, out)
        self.assertIn('RFD-1 has no passing test in layer feature', out)
        self.assertNotIn('RFD-1 has no passing test in layer unit', out)

    def test_a_skipped_test_does_not_prove_its_layer(self):
        code, out, _ = self.run_layers(layered(('app.unit.RefundTest', 'RFD-1 refunds', 'pass'),
                                               ('app.feature.Refund', 'RFD-1 refunds', 'skip')))
        self.assertEqual(code, 1, out)
        self.assertIn('RFD-1 has no passing test in layer feature', out)

    def test_every_named_layer_proven_passes_and_the_table_counts_each(self):
        code, out, err = self.run_layers(layered(('app.unit.RefundTest', 'RFD-1 refunds', 'pass'),
                                                 ('app.feature.Refund', 'RFD-1 refunds', 'pass'),
                                                 ('app.feature.Refund', 'RFD-1 refunds twice', 'pass')))
        self.assertEqual(code, 0, out + err)
        self.assertIn('RFD-1: 3 passing tests (feature 2, unit 1)', out)

    def test_a_criterion_without_layers_needs_any_passing_test(self):
        code, out, err = self.run_layers(layered(('app.unit.RefundTest', 'RFD-1 refunds', 'pass')), spec=SPEC)
        self.assertEqual(code, 0, out + err)

    def test_a_layer_the_config_does_not_declare_fails(self):
        code, out, _ = self.run_layers(layered(('app.unit.RefundTest', 'RFD-1 refunds', 'pass')),
                                       layers={'unit': r'\.unit\.'})
        self.assertEqual(code, 1, out)
        self.assertIn('RFD-1 names layer feature, which verify.layers does not declare', out)

    def test_waived_junit_cannot_prove_a_layer(self):
        self.write('.aidlc.json', json.dumps({'schema': 1, 'verify': fast('true', 'none — fixture', layers=LAYERS),
                                              'ci': 'none — fixture'}))
        self.commit('config')
        self.ready(spec=LAYERED_SPEC, test_text='# RFD-1\n')
        code, out, _ = self.cli('verify', 'refunds')
        self.assertEqual(code, 1, out)
        self.assertIn('RFD-1 names layers, which cannot be proved without JUnit', out)

    def test_a_failed_test_in_a_named_layer_fails(self):
        code, out, _ = self.run_layers(layered(('app.unit.RefundTest', 'RFD-1 refunds', 'pass'),
                                               ('app.feature.Refund', 'RFD-1 refunds', 'fail')))
        self.assertEqual(code, 1, out)
        self.assertIn('requirement tests failed: RFD-1', out)

    def test_two_layers_that_differ_only_in_case_fail_the_config(self):
        code, out, _ = self.run_layers(layered(('app.unit.RefundTest', 'RFD-1 refunds', 'pass')),
                                       layers={'unit': 'a', 'Unit': 'b'})
        self.assertEqual(code, 1, out)
        self.assertIn('verify.layers.Unit', out)

    def test_a_layer_pattern_that_is_not_a_regex_fails_the_config(self):
        code, out, _ = self.run_layers(layered(('app.unit.RefundTest', 'RFD-1 refunds', 'pass')), layers={'unit': '('})
        self.assertEqual(code, 1, out)
        self.assertIn('verify.layers.unit', out)

    def test_a_layer_the_config_does_not_declare_fails_the_specified_gate(self):
        self.write('.aidlc.json', json.dumps({'schema': 1, 'verify': fast('true', 'x/*.xml', layers={'unit': 'u'})}))
        self.commit('config')
        self.specified_ready()
        self.spec_file('spec.md', LAYERED_SPEC)
        code, out, _ = self.cli('check', 'refunds', '--to', 'specified')
        self.assertEqual(code, 1, out)
        self.assertIn('RFD-1 names layer feature, which verify.layers does not declare', out)

    def check_specified(self, config, spec):
        self.write('.aidlc.json', config)
        self.commit('config')
        self.specified_ready()
        self.spec_file('spec.md', spec)
        return self.cli('check', 'refunds', '--to', 'specified')

    def test_a_malformed_config_fails_the_specified_gate_of_a_spec_that_names_layers(self):
        code, out, _ = self.check_specified('{not json', LAYERED_SPEC)
        self.assertEqual(code, 1, out)
        self.assertIn('not valid JSON', out)

    def test_a_malformed_config_is_not_read_by_a_spec_without_layers(self):
        code, out, _ = self.check_specified('{not json', SPEC)
        self.assertEqual(code, 0, out)

    def test_a_broken_layer_pattern_is_named_at_the_specified_gate(self):
        config = json.dumps({'schema': 1, 'verify': fast('true', 'x/*.xml', layers={'unit': 'u', 'feature': '('})})
        code, out, _ = self.check_specified(config, LAYERED_SPEC)
        self.assertEqual(code, 1, out)
        self.assertIn('verify.layers.feature', out)

    def test_a_layer_list_that_is_not_names_joined_by_plus_fails_the_spec(self):
        spec = SPEC.replace('shows the payer is paid back.', 'shows the payer is paid back. (Verify: test unit+)')
        self.write('.aidlc.json', json.dumps({'schema': 1, 'verify': fast('true', 'none — fixture')}))
        self.specified_ready()
        self.spec_file('spec.md', spec)
        code, out, _ = self.cli('check', 'refunds', '--to', 'specified')
        self.assertEqual(code, 1, out)
        self.assertIn('is not a layer list', out)


if __name__ == '__main__':
    unittest.main()


def report_to(path, xml):
    """A stand-in runner that writes the JUnit report `xml` to `path` (relative to the config's folder)."""
    return sys.executable + ' -c "import pathlib,sys; p=pathlib.Path(sys.argv[1]); p.parent.mkdir(parents=True, exist_ok=True); ' \
                            'p.write_text(sys.argv[2])" %s %s' % (path, xml)


def touch(path):
    return sys.executable + ' -c "import pathlib; p=pathlib.Path(\'%s\'); p.parent.mkdir(parents=True, exist_ok=True); p.touch()"' % path


TIERED_SPEC = SPEC.replace('shows the payer is paid back.', 'shows the payer is paid back. (Verify: test unit+perf)')
TIERED_LAYERS = {'unit': r'\.unit\.', 'perf': {'pattern': r'\.perf\.', 'tier': 'slow'}}
UNIT_PASS = layered(('app.unit.RefundTest', 'RFD-1 refunds', 'pass'))
PERF_PASS = layered(('app.perf.RefundLoad', 'RFD-1 refunds under load', 'pass'))


class TiersTest(ConfigCase):
    """`verify.layers` may name a slow tier: the fast tier runs first and a failure there stops the slow one."""

    def run_tiers(self, fast, slow, layers=TIERED_LAYERS, spec=TIERED_SPEC, slow_block=True):
        tiers = {'fast': {'cmd': fast, 'junit': 'ignored/junit.xml'}}
        if slow_block:
            tiers['slow'] = {'cmd': slow, 'junit': 'ignored/slow.xml'}
        self.write('.aidlc.json', json.dumps({'schema': 1, 'verify': {'tiers': tiers, 'layers': layers}, 'ci': 'none — fixture'}))
        self.commit('config')
        self.ready(spec=spec, test_text='# RFD-1\n')
        return self.cli('verify', 'refunds')

    def test_a_criterion_is_proven_across_both_tiers(self):
        code, out, err = self.run_tiers(report_to('ignored/junit.xml', UNIT_PASS), report_to('ignored/slow.xml', PERF_PASS))
        self.assertEqual(code, 0, out + err)
        self.assertIn('RFD-1: 2 passing tests (perf 1, unit 1)', out)

    def test_a_failing_fast_tier_stops_the_slow_one(self):
        marker = self.repo / 'ignored' / 'slow-ran'
        code, out, _ = self.run_tiers(RED, touch('ignored/slow-ran'))
        self.assertEqual(code, 1, out)
        self.assertFalse(marker.exists(), 'the slow command ran although the fast tier failed')
        self.assertIn('slow tier not run', out)

    def test_a_fast_tier_that_writes_failed_tests_stops_the_slow_one(self):
        marker = self.repo / 'ignored' / 'slow-ran'
        fast = report_to('ignored/junit.xml', layered(('app.unit.RefundTest', 'RFD-1 refunds', 'fail')))
        code, out, _ = self.run_tiers(fast + ' && ' + touch('ignored/other'), touch('ignored/slow-ran'))
        self.assertEqual(code, 1, out)
        self.assertFalse(marker.exists())
        self.assertIn('slow tier not run', out)

    def test_the_slow_tier_runs_when_the_fast_tier_passes_and_its_failure_fails_verify(self):
        code, out, _ = self.run_tiers(report_to('ignored/junit.xml', UNIT_PASS),
                                      report_to('ignored/slow.xml', layered(('app.perf.RefundLoad', 'RFD-1 under load', 'fail'))))
        self.assertEqual(code, 1, out)
        self.assertIn('requirement tests failed: RFD-1', out)

    def test_a_slow_command_that_exits_nonzero_fails_verify(self):
        code, out, _ = self.run_tiers(report_to('ignored/junit.xml', UNIT_PASS), RED)
        self.assertEqual(code, 1, out)
        self.assertIn('the slow command exited 1', out)

    def test_a_slow_layer_without_a_slow_block_fails_the_config(self):
        code, out, _ = self.run_tiers(report_to('ignored/junit.xml', UNIT_PASS), '', slow_block=False)
        self.assertEqual(code, 1, out)
        self.assertIn('verify.layers.perf', out)
        self.assertIn('verify.tiers.slow', out)

    def test_an_unknown_tier_fails_the_config(self):
        code, out, _ = self.run_tiers(report_to('ignored/junit.xml', UNIT_PASS), 'true',
                                      layers={'unit': {'pattern': 'u', 'tier': 'medium'}})
        self.assertEqual(code, 1, out)
        self.assertIn('verify.layers.unit', out)

    def test_a_layer_given_as_an_object_without_a_tier_is_fast(self):
        layers = {'unit': {'pattern': r'\.unit\.'}, 'perf': {'pattern': r'\.perf\.', 'tier': 'slow'}}
        code, out, err = self.run_tiers(report_to('ignored/junit.xml', UNIT_PASS), report_to('ignored/slow.xml', PERF_PASS),
                                        layers=layers)
        self.assertEqual(code, 0, out + err)

    def test_a_slow_block_without_a_command_or_report_fails_the_config(self):
        self.write('.aidlc.json', json.dumps({'schema': 1, 'verify': {'tiers': {'fast': {'cmd': 'true', 'junit': 'x/*.xml'},
                                                                                  'slow': {'cmd': 'true'}}}}))
        self.commit('config')
        self.ready(spec=SPEC, test_text='# RFD-1\n')
        code, out, _ = self.cli('verify', 'refunds')
        self.assertEqual(code, 1, out)
        self.assertIn('verify.tiers.slow', out)

    def run_mutation_only(self, slow_cmd):
        tiers = {'fast': {'cmd': report_to('ignored/junit.xml', UNIT_PASS), 'junit': 'ignored/junit.xml'},
                 'slow': {'cmd': slow_cmd, 'junit': 'none — pitest judges by its exit code and writes no JUnit report'}}
        self.write('.aidlc.json', json.dumps({'schema': 1, 'verify': {'tiers': tiers, 'layers': {'unit': r'\.unit\.'}},
                                              'ci': 'none — fixture'}))
        self.commit('config')
        self.ready(spec=SPEC, test_text='# RFD-1\n')
        return self.cli('verify', 'refunds')

    def test_a_mutation_only_slow_tier_passes_on_its_exit_code_when_its_junit_is_waived(self):
        code, out, err = self.run_mutation_only('true')
        self.assertEqual(code, 0, out + err)

    def test_a_mutation_only_slow_tier_that_exits_nonzero_fails_verify(self):
        code, out, _ = self.run_mutation_only('exit 3')
        self.assertEqual(code, 1, out)
        self.assertIn('the slow command exited 3', out)

    def test_a_slow_layer_in_a_tier_whose_junit_is_waived_fails_the_config(self):
        self.write('.aidlc.json', json.dumps({'schema': 1, 'verify': {
            'tiers': {'fast': {'cmd': 'true', 'junit': 'x/*.xml'}, 'slow': {'cmd': 'true', 'junit': 'none — mutation'}},
            'layers': TIERED_LAYERS}}))
        self.commit('config 3')
        self.ready(spec=TIERED_SPEC, test_text='# RFD-1\n')
        code, out, _ = self.cli('verify', 'refunds')
        self.assertEqual(code, 1, out)
        self.assertIn('whose JUnit is waived', out)

    def test_a_guardrail_tool_may_be_run_by_the_slow_command(self):
        tiers = {'fast': {'cmd': report_to('ignored/junit.xml', UNIT_PASS), 'junit': 'ignored/junit.xml'},
                 'slow': {'cmd': report_to('ignored/slow.xml', PERF_PASS) + ' && echo pitest', 'junit': 'ignored/slow.xml'}}
        verify = {'tiers': tiers, 'layers': TIERED_LAYERS,
                  'guardrails': {'mutation': 'pitest', 'lint': 'none — fixture', 'secrets': 'none — fixture'}}
        self.write('.aidlc.json', json.dumps({'schema': 1, 'verify': verify, 'ci': 'none — fixture'}))
        self.commit('config')
        self.ready(spec=TIERED_SPEC, test_text='# RFD-1\n')
        code, out, err = self.cli('verify', 'refunds')
        self.assertEqual(code, 0, out + err)

    def test_a_config_without_a_fast_tier_fails_the_config(self):
        self.write('.aidlc.json', json.dumps({'schema': 1, 'verify': {'tiers': {'slow': {'cmd': 'true', 'junit': 'x/*.xml'}}}}))
        self.commit('config')
        self.ready(spec=SPEC, test_text='# RFD-1\n')
        code, out, _ = self.cli('verify', 'refunds')
        self.assertEqual(code, 1, out)
        self.assertIn('verify.tiers', out)
