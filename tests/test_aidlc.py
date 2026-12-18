"""Tests for scripts/aidlc.py, the AIDLC lifecycle engine (the stage skills).

Every git call runs with GIT_CONFIG_GLOBAL=/dev/null and GIT_CONFIG_NOSYSTEM=1, HOME is a temp folder and
AIDLC_GH points at a missing or fake `gh`, so the real user config, state and GitHub are never touched.
Run: python3 -m unittest discover -s tests -v
"""
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGIN = ROOT / 'plugins' / 'aegisops-harness'


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, PLUGIN / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


aidlc = load('aidlc', 'scripts/aidlc.py')

SPEC = """# SPEC: Refunds

## Goal
Support staff refund a captured payment so that the customer is paid back.

## Context
- Payments are captured through the PSP; refunds go back through it.
- Assumption: one currency per payment (no source)

## Constraints
- A refund never exceeds the captured amount.

### Security
Refunds move money: authorization by role; amounts validated server side.

## Acceptance Criteria
- [ ] RFD-1: A support agent refunds a captured payment in full; test_refund_full shows the payer is paid back.
- [ ] RFD-2: Refunds are visible within 60 s (Verify: check — k6 run load/refund-visibility.js)

## Non-Goals
- Partial refunds.
"""
TASKS = """# Plan

## T1: Refund model
Blocked by: none
Covers: RFD-1
Test: true
Files: src/refunds/model.py (new)
- [ ] a full refund returns the captured amount

## T2: Load test
Blocked by: T1
Covers: RFD-2
Test: true
Files: load/refund-visibility.js (new)
- [ ] p95 visibility <= 60 s
"""
TASKS_TICKED = TASKS.replace("- [ ]", "- [x]")  # every done check ticked: the tasks are done
PLAN = """# PLAN: Refunds

## Approach
One refund service behind the console; the PSP call is idempotent.

## Trade-offs
- Refund in the console vs a batch job: the console keeps a person in the loop; a batch job is faster to build but unsafe.

## Files Affected
- src/refunds/model.py (new)
- load/refund-visibility.js (new)

## Sequencing
Model first (T1), then the load test (T2).
"""
REVIEW = """---
round: 1
---
## Checklist
- acceptance: pass — RFD-1 walked against src/refunds/model.py, RFD-2 by the load test
- standards: pass — no violation
- tests: pass — the refund test asserts the returned amount
- security: n.a. — the diff touches no trust boundary

## Findings
- [x] R1 (blocker): src/refunds/model.py:3 — over-capture accepted — fixed: guard added in 4f2a1c
- [x] R2 (nit): src/refunds/model.py:9 — rename amt — cleared: matches the PSP field name

Verdict: APPROVE
"""
SHIP = """---
decision: GO
---
## Checks
- CI: green

## Rollback
Revert the merge commit.

## Post-release verification
Smoke test the refund endpoint.
"""
LEARN = """## Learn
- Spec: accurate; RFD-3 gained a one-minute bound in review.
- Plan: missed that the ledger write needs its own transaction.
- Checks: none wrong.
- Rules: money writes go through the ledger service.
- Next: partial refunds.
"""
ENV = {'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1',
       'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@example.com',
       'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@example.com'}


def doc_blocks():
    """{spec.md, plan.md, tasks.md, review.md, integrate.md, learn.md: the example block each stage skill carries}."""
    kinds = (('# SPEC', 'spec.md'), ('# PLAN', 'plan.md'), ('## T1', 'tasks.md'), ('---\nround', 'review.md'),
             ('---\ndecision', 'integrate.md'), ('## Learn', 'learn.md'))
    blocks = {}
    for stage in ('specify', 'plan', 'verify', 'integrate', 'learn'):
        text = (PLUGIN / 'skills' / stage / 'SKILL.md').read_text()
        for block in re.findall(r'^```markdown\n(.*?)^```', text, re.M | re.S):
            for start, name in kinds:
                if block.startswith(start):
                    blocks.setdefault(name, block)
    return blocks


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = pathlib.Path(tmp.name).resolve()
        self.home, self.repo = self.base / 'home', self.base / 'repo'
        self.home.mkdir()
        self.repo.mkdir()
        patcher = mock.patch.dict(os.environ, {**ENV, 'HOME': str(self.home), 'AIDLC_GH': str(self.base / 'no-gh')})
        patcher.start()
        self.addCleanup(patcher.stop)
        cwd = os.getcwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, cwd)
        self.git('init', '-q', '-b', 'main')
        self.write('.gitignore', 'ignored/\n*.log\n')
        self.write('src/app.py', 'x = 1\n')
        self.git('add', '-A')
        self.git('commit', '-qm', 'base')
        self.spec = self.repo / 'docs' / 'specs' / 'refunds'

    # helpers -------------------------------------------------------------------------------------------------
    def git(self, *args):
        return subprocess.run(['git', *args], cwd=self.repo, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, message='work'):
        self.git('add', '-A')
        self.git('commit', '-qm', message)

    def write(self, rel, text):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def spec_file(self, name, text, spec=None):
        path = (spec or self.spec) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def readme(self, spec=None, body='# refunds\n', **meta):
        fields = {'status': 'proposed', 'key': 'RFD', 'security': 'required',
                  'approved_by': 'Tea (2026-11-19)', 'plan_approved_by': 'Tea (2026-11-19)', 'updated': '2026-11-19'}
        fields.update(meta)
        text = '---\n' + ''.join(f'{k}: {v}\n' for k, v in fields.items() if v is not None) + '---\n' + body
        return self.spec_file('README.md', text, spec)

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = aidlc.main([str(a) for a in argv])
        return code, out.getvalue(), err.getvalue()

    def cli_json(self, *argv):
        code, out, err = self.cli(*argv, '--json')
        try:
            return code, json.loads(out)
        except ValueError:
            self.fail(f'not JSON: {out!r} {err!r}')

    def pin(self, cmd='true', junit='none — the fixture runner writes no JUnit', **top):
        """Write the repository config (.aidlc.json) in the working tree. With none on main this is onboarding mode,
        which the engine accepts with a warning; reading it from the default branch is tested in test_proof.py."""
        config = {'schema': 1, 'verify': {'tiers': {'fast': {'cmd': cmd, 'junit': junit}}},
                  'ci': 'none — the fixture has no CI'}
        config.update(top)
        return self.write('.aidlc.json', json.dumps(config, indent=2) + '\n')

    def verify(self, cmd='true', junit=None, as_json=False, **config):
        """Pin `cmd` (and a JUnit glob) and run `aidlc verify`: the command is the config's, not an argument."""
        if junit:
            config['junit'] = junit
        self.pin(cmd, **config)
        return (self.cli_json if as_json else self.cli)('verify', 'refunds')

    def fails(self, findings):
        return [m for level, m in findings if level == 'FAIL']

    def assertFails(self, findings, needle):
        failures = self.fails(findings)
        self.assertTrue(any(needle in m for m in failures), f'{needle!r} not in {failures}')

    def assertPasses(self, findings):
        self.assertEqual(self.fails(findings), [])

    # stage builders ------------------------------------------------------------------------------------------
    def specified_ready(self, **meta):
        self.readme(**meta)
        self.spec_file('spec.md', SPEC)

    def planned_ready(self):
        self.specified_ready(status='specified')
        self.spec_file('plan.md', PLAN)
        self.spec_file('tasks.md', TASKS)

    def executing(self):
        self.planned_ready()
        self.readme(status='planned')
        self.git('checkout', '-q', '-b', 'feat/refunds')
        code, out, err = self.cli('advance', 'refunds', 'executing')
        self.assertEqual(code, 0, out + err)

    def tasks_done(self):
        """Executing, code written and committed, every ticket done; the pinned command is `true`."""
        self.executing()
        self.write('src/refunds/model.py', 'def refund(amount):\n    return amount\n')
        self.write('tests/test_refunds.py', '# RFD-1: refund a captured payment\n')
        self.write('load/refund-visibility.js', 'export default function () {}\n')
        self.pin()
        self.spec_file('tasks.md', TASKS_TICKED)
        self.commit('code')

    def verified_ready(self):
        """Tasks done, the review closed (review.md), `advance verified` passed: the book's Verify phase is over."""
        self.tasks_done()
        self.spec_file('review.md', REVIEW)
        code, out, err = self.cli('advance', 'refunds', 'verified')
        self.assertEqual(code, 0, out + err)

    def integrated_ready(self):
        """Verified, integrate.md written; `advance integrated` is the next step (the merge waits for it)."""
        self.verified_ready()
        self.spec_file('integrate.md', SHIP)

    def fake_gh(self, output, code=0):
        gh = self.base / 'fake-gh'
        gh.write_text('#!/bin/sh\necho "$@" >> "$AIDLC_FAKE_LOG"\nprintf \'%s\' "$AIDLC_FAKE_OUT"\nexit '
                      + str(code) + '\n')
        os.environ['AIDLC_FAKE_LOG'] = str(self.base / 'gh-calls.log')
        gh.chmod(0o755)
        os.environ['AIDLC_GH'] = str(gh)
        os.environ['AIDLC_FAKE_OUT'] = output


class DocContractTest(Base):
    def test_the_skill_examples_pass_their_own_parsers(self):
        blocks = doc_blocks()
        self.assertTrue({'spec.md', 'plan.md', 'tasks.md', 'review.md', 'integrate.md', 'learn.md'} <= set(blocks), set(blocks))
        stories, findings = aidlc.parse_spec(blocks['spec.md'], 'spec.md', 'RFD')
        self.assertEqual(self.fails(findings) + self.fails(aidlc.spec_findings(blocks['spec.md'], 'spec.md', stories)), [])
        self.assertTrue(stories)
        self.assertEqual(self.fails(aidlc.plan_doc_findings(blocks['plan.md'], 'plan.md')), [])
        tasks, findings = aidlc.parse_tasks(blocks['tasks.md'], 'tasks.md')
        self.assertEqual(findings, [])
        self.assertTrue(tasks)
        review, problems = aidlc.parse_review(blocks['review.md'], 'review.md')
        self.assertEqual(problems, [])
        self.assertEqual(self.fails(aidlc.review_findings(review, 'review.md')), [])
        found, _ = aidlc.parse_integrate(blocks['integrate.md'], 'integrate.md')
        self.assertEqual(aidlc.integrate_findings(found, 'integrate.md'), [])
        answers, _ = aidlc.parse_learn(blocks['learn.md'], 'learn.md')
        self.assertEqual(aidlc.learn_findings(answers, 'learn.md'), [])

    def test_learn_amends_spec_and_plan_through_approval(self):
        learn = (PLUGIN / 'skills' / 'learn' / 'SKILL.md').read_text()
        self.assertIn('amends `spec.md` or `plan.md`', learn)
        self.assertIn('`/aegisops-harness:approve <slug>`', learn)
        self.assertIn('`/aegisops-harness:approve <slug> --plan`', learn)
        self.assertIn('without advancing', learn)

    def test_the_two_stops_ask_with_recommended_options_and_nothing_else(self):
        root = PLUGIN
        aidlc = (root / 'skills' / 'aidlc' / 'SKILL.md').read_text()
        self.assertIn('Two stops: the spec and the plan', aidlc)
        self.assertIn('no other question', aidlc)
        self.assertNotIn('99%', aidlc)  # the rounds and the checklist live in the stage skills only
        for stage in ('specify', 'plan'):  # run alone, each stage asks in rounds until 99% sure, with its own checklist
            text = (root / 'skills' / stage / 'SKILL.md').read_text()
            for needle in ('up to 4 questions', '99% sure', 'Confidence', 'alone or inside'):
                self.assertIn(needle, text, stage)
        self.assertNotIn('ask the user to type', (root / 'skills' / 'specify' / 'SKILL.md').read_text())

    def test_the_run_is_visible_tasks_and_foreground_commands(self):
        root = PLUGIN
        for stage, needles in (('aidlc', ('visible task', 'completed', 'foreground')), ('execute', ('visible task', 'foreground', 'git add -f docs/specs/<slug>')),
                               ('verify', ('foreground', 'polling'))):
            text = (root / 'skills' / stage / 'SKILL.md').read_text()
            for needle in needles:
                self.assertIn(needle, text, stage)

    def test_the_execute_stage_task_stays_and_its_task_tasks_carry_its_name(self):
        """The task list is flat: the stage task is the parent in name only, so the per-task tasks say whose they are."""
        aidlc = (PLUGIN / 'skills' / 'aidlc' / 'SKILL.md').read_text()
        execute = (PLUGIN / 'skills' / 'execute' / 'SKILL.md').read_text()
        self.assertIn('`Execute · T<n>: <title>`', execute)
        rule = (PLUGIN / 'rules' / 'execution.md').read_text()
        self.assertIn('never renamed or replaced', aidlc)
        self.assertIn('there is no stage task', execute)
        for text in (execute, rule):
            self.assertIn('never in its place', text)
        self.assertNotIn('one task per stage, or per task', rule)

    def test_the_docs_commands_are_restored_and_speak_the_lean_lifecycle(self):
        root = PLUGIN
        for name in ('generate-service-docs', 'upgrade-service-docs'):
            text = (root / 'skills' / name / 'SKILL.md').read_text()
            self.assertTrue(text.startswith(f'---\nname: {name}\ndescription:'), name)
            self.assertIn('disable-model-invocation: true', text)
        upgrade = (root / 'skills' / 'upgrade-service-docs' / 'SKILL.md').read_text()
        layout = (root / 'references' / 'documentation-layout.md').read_text()
        for gone in ('aidlc.py" trace', 'advance <spec> implemented', 'tickets.md', 'ledger.md', 'partially-implemented'):
            self.assertNotIn(gone, upgrade)
            self.assertNotIn(gone, layout)
        self.assertIn('docs_promoted', upgrade)
        self.assertIn('upgrade-service-docs', (root / 'skills' / 'learn' / 'SKILL.md').read_text())

    def test_each_stage_carries_its_own_format(self):
        own = {'specify': '## Acceptance Criteria', 'plan': '## Trade-offs', 'verify': 'Verdict: APPROVE',
               'learn': '## Learn', 'integrate': '## Post-release verification'}
        for stage, needle in own.items():
            self.assertIn(needle, (PLUGIN / 'skills' / stage / 'SKILL.md').read_text(), stage)


class AcceptedGateTest(Base):
    def test_passes_with_complete_artifacts(self):
        self.specified_ready()
        self.assertPasses(aidlc.check(self.spec, 'specified'))
        self.assertEqual(aidlc.check(self.spec)[-1][0], 'OK')  # default target: the next stage

    def test_key_must_be_two_to_six_capitals(self):
        for key in ('', 'rfd', 'R', 'REFUNDS'):
            self.specified_ready(key=key)
            self.assertFails(aidlc.check(self.spec, 'specified'), 'key')

    def test_key_must_be_unique_across_specs(self):
        self.specified_ready()
        self.readme(spec=self.repo / 'svc' / 'docs' / 'specs' / 'old', status='integrated')
        self.assertFails(aidlc.check(self.spec, 'specified'), 'svc/docs/specs/old')

    def test_spec_problems(self):
        cases = {
            'no "## Goal"': SPEC.replace('## Goal\nSupport staff refund a captured payment so that the customer is paid back.\n', ''),
            '"## Non-Goals" is empty': SPEC.replace('- Partial refunds.\n', ''),
            'no acceptance criterion': re.sub(r'\n- \[ \] RFD-1.*\n- \[ \] RFD-2.*\n', '\n', SPEC),
            'is not test, check': SPEC.replace('(Verify: check — k6 run load/refund-visibility.js)', '(Verify: unit)'),
            'needs "— <command': SPEC.replace('(Verify: check — k6 run load/refund-visibility.js)', '(Verify: check)'),
            'must start with the key': SPEC.replace('RFD-2:', 'XYZ-2:'),
            'duplicate acceptance criterion': SPEC.replace('RFD-2:', 'RFD-1:'),
        }
        for needle, text in cases.items():
            self.specified_ready()
            self.spec_file('spec.md', text)
            self.assertFails(aidlc.check(self.spec, 'specified'), needle)

    def test_a_numbered_list_of_criteria_is_accepted(self):
        numbered = SPEC.replace('- [ ] RFD-1: ', '1. ').replace('- [ ] RFD-2: ', '2. ')
        self.specified_ready()
        self.spec_file('spec.md', numbered)
        self.assertPasses(aidlc.check(self.spec, 'specified'))
        criteria, _ = aidlc.parse_spec(numbered, 'spec.md', 'RFD')
        self.assertEqual([c['id'] for c in criteria], ['RFD-1', 'RFD-2'])
        self.assertEqual(criteria[1]['verify'], 'check')

    def test_security_decisions_or_a_reasoned_waiver(self):
        no_security = SPEC.replace('### Security\n', '### Notes\n')
        self.specified_ready()
        self.spec_file('spec.md', no_security)
        self.assertFails(aidlc.check(self.spec, 'specified'), 'security controls')
        self.specified_ready(security='not-applicable — internal batch job, no trust boundary')
        self.spec_file('spec.md', no_security)
        self.assertPasses(aidlc.check(self.spec, 'specified'))
        self.specified_ready(security='not-applicable')
        self.spec_file('spec.md', no_security)
        self.assertFails(aidlc.check(self.spec, 'specified'), 'reason')

    def test_approved_by_is_required(self):
        for value in (None, '', '<name> (<date>)'):
            self.specified_ready(approved_by=value)
            self.assertFails(aidlc.check(self.spec, 'specified'), 'approved_by')


class PlannedGateTest(Base):
    def plan(self, text, **meta):
        self.specified_ready(status='specified', **meta)
        self.spec_file('plan.md', PLAN)
        self.spec_file('tasks.md', text)
        return aidlc.check(self.spec, 'planned')

    def ticket(self, tid, covers='RFD-1, RFD-2', depends='none', files=None, status=None):
        lines = [f'## {tid}: task {tid}']
        for name, value in (('Blocked by', depends), ('Covers', covers), ('Status', status),
                            ('Files', files if files is not None else f'src/{tid.lower()}.py')):
            if value is not None:
                lines.append(f'{name}: {value}')
        return '\n'.join(lines) + '\n- [ ] done check\n\n'

    def test_passes(self):
        self.assertPasses(self.plan(TASKS))

    def test_a_task_without_a_done_check_fails_the_planned_gate(self):
        text = self.ticket('T1', covers='RFD-1, RFD-2').replace('- [ ] done check\n', '')
        self.assertFails(self.plan(text), 'T1 has no done check')

    def test_plan_approval_is_required(self):
        """The planned gate needs plan_approved_by: a second human gate, after the spec's."""
        for value in (None, '', '<name> (<date>)'):
            self.assertFails(self.plan(TASKS, plan_approved_by=value), 'plan_approved_by')
        self.assertPasses(self.plan(TASKS, plan_approved_by='Tea (delegated in request)'))

    def test_the_spec_approval_alone_does_not_pass_planned(self):
        self.assertFails(self.plan(TASKS, plan_approved_by=None), 'aidlc approve refunds --plan')

    def test_plan_missing_or_empty(self):
        self.specified_ready(status='specified')
        self.spec_file('plan.md', PLAN)
        self.assertFails(aidlc.check(self.spec, 'planned'), 'tasks.md: missing')
        self.assertFails(self.plan('# Plan\nProse only.\n'), 'defines no task')

    def test_plan_md_needs_its_four_sections(self):
        self.specified_ready(status='specified')
        self.spec_file('tasks.md', TASKS)
        self.assertFails(aidlc.check(self.spec, 'planned'), 'plan.md: missing')
        for section in ('Approach', 'Trade-offs', 'Files Affected', 'Sequencing'):
            self.spec_file('plan.md', re.sub(rf'## {section}\n.*?\n(?=## |\Z)', f'## {section}\n\n', PLAN, flags=re.S))
            self.assertFails(aidlc.check(self.spec, 'planned'), f'"## {section}" is empty')
            self.spec_file('plan.md', PLAN.replace(f'## {section}', '## Other'))
            self.assertFails(aidlc.check(self.spec, 'planned'), f'no "## {section}" section')
        self.spec_file('plan.md', PLAN)
        self.assertPasses(aidlc.check(self.spec, 'planned'))

    def test_a_test_that_is_the_full_suite_warns(self):
        self.pin('make test')
        text = self.ticket('T1', covers='RFD-1').replace('Files:', 'Test: make test\nFiles:') + \
            self.ticket('T2').replace('Files:', 'Test: make unit -k t2\nFiles:')
        findings = self.plan(text)
        self.assertPasses(findings)
        warns = [m for level, m in findings if level == 'WARN']
        self.assertTrue(any('T1' in m and 'runs the full suite' in m and 'narrow it' in m for m in warns), warns)
        self.assertFalse(any('T2' in m and 'full suite' in m for m in warns), warns)

    def test_oversized_tasks_warn_but_do_not_fail(self):
        big = self.ticket('T1', covers='RFD-1', files='src/api/a.py, src/db/b.py, src/ui/c.py, tests/d.py')
        wordy = '## T2: add the model and the endpoint and the docs\nBlocked by: none\nCovers: RFD-2\nFiles: src/m.py\n- [ ] ok\n'
        findings = self.plan(big + wordy)
        self.assertPasses(findings)
        warns = [m for level, m in findings if level == 'WARN']
        self.assertTrue(any('T1' in m and 'split' in m and 'files' in m for m in warns), warns)
        self.assertTrue(any('T2' in m and '"and"' in m for m in warns), warns)
        calm = self.plan(self.ticket('T1', covers='RFD-1', files='src/a.py, src/b.py, src/c.py') + self.ticket('T2'))
        self.assertEqual([m for level, m in calm if level == 'WARN' and 'split' in m], [])

    def test_ticket_structure_failures(self):
        cases = {
            'duplicate task': self.ticket('T1') + self.ticket('T1', files='src/other.py'),
            'unknown T9': self.ticket('T1', depends='T9'),
            'covers nothing': self.ticket('T1', covers=None) + self.ticket('T2'),
            'needs a reason': self.ticket('T1', covers='none') + self.ticket('T2'),
            'unknown requirement RFD-7': self.ticket('T1', covers='RFD-1, RFD-2, RFD-7'),
            'RFD-2 is not covered': self.ticket('T1', covers='RFD-1'),
            'dependency cycle': self.ticket('T1', covers='RFD-1', depends='T2')
                                + self.ticket('T2', covers='RFD-2', depends='T1'),
        }
        for needle, text in cases.items():
            self.assertFails(self.plan(text), needle)

    def test_two_tasks_that_share_files_are_a_valid_plan(self):
        text = self.ticket('T1', covers='RFD-1', files='src/a.py') + self.ticket('T2', covers='RFD-2', files='src/**')
        self.assertPasses(self.plan(text))


class NextTest(Base):
    def test_next_lists_the_ready_tasks_in_order(self):
        self.planned_ready()
        code, payload = self.cli_json('next', 'refunds')
        self.assertEqual(payload['ready'], ['T1'])
        self.spec_file('tasks.md', TASKS.replace('- [ ] a full', '- [x] a full'))  # ticking the checks is finishing the task
        _, payload = self.cli_json('next', 'refunds')
        self.assertEqual(payload['ready'], ['T2'])
        self.assertNotIn('batches', payload)

class BuildingGateTest(Base):
    def test_needs_a_feature_branch_and_binds_it(self):
        self.planned_ready()
        self.readme(status='planned')
        self.assertFails(aidlc.check(self.spec, 'executing'), 'default branch')
        self.git('checkout', '-q', '-b', 'feat/refunds')
        self.assertEqual(self.cli('advance', 'refunds', 'executing')[0], 0)
        self.assertIn('branch: feat/refunds', (self.spec / 'README.md').read_text())
        self.git('checkout', '-q', '-b', 'other')
        self.assertFails(aidlc.check(self.spec, 'executing'), 'branch: feat/refunds but the current branch is other')


class TaskStatusTest(Base):
    """The book's tasks.md is a checklist: a task is done when every "Done when" box is ticked. There is no status."""

    def tasks(self, text):
        return aidlc.parse_tasks(text, 'tasks.md')

    def test_a_task_is_done_when_every_check_is_ticked_and_there_is_at_least_one(self):
        tasks, findings = self.tasks(TASKS)
        self.assertEqual([t['done'] for t in tasks], [False, False])
        tasks, _ = self.tasks(TASKS_TICKED)
        self.assertEqual([t['done'] for t in tasks], [True, True])
        two = TASKS.replace('- [ ] a full refund returns the captured amount', '- [x] one\n- [ ] two')
        self.assertEqual([t['done'] for t in self.tasks(two)[0]], [False, False])
        none = TASKS.replace('- [ ] a full refund returns the captured amount\n', '')
        self.assertFalse(self.tasks(none)[0][0]['done'])

    def test_an_unticked_check_blocks_verified_and_a_task_with_no_check_fails(self):
        self.tasks_done()
        self.spec_file('review.md', REVIEW)
        self.spec_file('tasks.md', TASKS_TICKED.replace('- [x] a full', '- [ ] a full'))
        self.assertFails(aidlc.check(self.spec, 'verified'), 'T1 is not done')
        self.spec_file('tasks.md', TASKS_TICKED.replace('- [x] a full refund returns the captured amount\n', ''))
        self.assertFails(aidlc.check(self.spec, 'verified'), 'T1 has no done check')

    def test_crlf_files_keep_their_line_endings(self):
        self.executing()
        for name in ('tasks.md', 'README.md'):
            path = self.spec / name
            path.write_bytes(path.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
        self.assertEqual(self.cli('advance', 'refunds', 'planned', '--back', '--reason', 'x')[0], 0)
        for name in ('tasks.md', 'README.md'):
            data = (self.spec / name).read_bytes()
            self.assertEqual(data.count(b'\n'), data.count(b'\r\n'), name)


class VerifiedGateTest(Base):
    def test_passes_when_every_ticket_is_done_and_every_story_has_a_test(self):
        self.tasks_done()
        self.spec_file('review.md', REVIEW)
        self.assertPasses(aidlc.check(self.spec, 'verified'))

    def test_an_open_ticket_or_criterion_fails(self):
        self.tasks_done()
        self.spec_file('tasks.md', TASKS_TICKED.replace('- [x] p95', '- [ ] p95'))
        failures = self.fails(aidlc.check(self.spec, 'verified'))
        self.assertTrue(any('T2 is not done' in m for m in failures), failures)
        self.assertTrue(any('T2 acceptance criterion not ticked' in m for m in failures), failures)

    def test_a_test_story_without_a_test_file_fails(self):
        self.tasks_done()
        (self.repo / 'tests' / 'test_refunds.py').unlink()
        self.assertFails(aidlc.check(self.spec, 'verified'), 'RFD-1 (Verify: test) is not referenced by any test file')

    def test_no_pinned_command_fails(self):
        self.tasks_done()
        (self.repo / '.aidlc.json').unlink()
        self.assertFails(aidlc.check(self.spec, 'verified'), 'no pinned verify command')


class StatelessVerifyTest(Base):
    """`advance verified` runs the pinned command itself; nothing stored is trusted."""

    def test_advance_runs_the_suite_and_moves_on_when_it_is_green(self):
        self.tasks_done()
        self.spec_file('review.md', REVIEW)
        self.pin(f'{sys.executable} -c "open(\'ignored/ran.txt\', \'w\') if __import__(\'os\').makedirs(\'ignored\', '
                 f'exist_ok=True) is None else 0"')
        self.commit('config')
        code, out, err = self.cli('advance', 'refunds', 'verified')
        self.assertEqual(code, 0, out + err)
        self.assertTrue((self.repo / 'ignored' / 'ran.txt').exists())
        self.assertIn('status: verified', (self.spec / 'README.md').read_text())

    def test_advance_refuses_a_red_suite_whatever_was_run_before(self):
        self.tasks_done()
        self.spec_file('review.md', REVIEW)
        self.assertEqual(self.verify()[0], 0)  # an earlier green run proves nothing now
        self.pin('false')
        code, out, _ = self.cli('advance', 'refunds', 'verified')
        self.assertEqual(code, 1, out)
        self.assertIn('exited 1', out)
        self.assertIn('status: executing', (self.spec / 'README.md').read_text())

    def test_nothing_is_written_by_a_run(self):
        self.tasks_done()
        before = {p.name: p.read_bytes() for p in self.spec.iterdir()}
        self.assertEqual(self.cli('verify', 'refunds')[0], 0)
        self.assertEqual({p.name: p.read_bytes() for p in self.spec.iterdir()}, before)
        self.assertFalse((self.spec / 'ledger.md').exists())

    def test_the_static_gate_is_checked_before_the_suite_runs(self):
        self.tasks_done()
        self.spec_file('tasks.md', TASKS_TICKED.replace('- [x] p95', '- [ ] p95'))
        self.pin(f'{sys.executable} -c "import os; os.makedirs(\'ignored\', exist_ok=True); '
                 f'open(\'ignored/ran.txt\', \'w\')"')
        self.assertEqual(self.cli('advance', 'refunds', 'verified')[0], 1)
        self.assertFalse((self.repo / 'ignored' / 'ran.txt').exists())

    def test_the_command_is_not_an_argument(self):
        self.tasks_done()
        code, _, err = self.cli('verify', 'refunds', '--cmd', 'echo hi')
        self.assertEqual(code, 2)
        self.assertIn('unrecognized arguments', err)


class VerifyReviewTest(Base):
    """The review half of the verified gate (the book's Layer 2)."""
    """One reviewer, one checklist: pass/fail/n.a., findings closed with fixed: or cleared:, a verdict."""

    def setUp(self):
        super().setUp()
        self.tasks_done()

    def review(self, text):
        self.spec_file('review.md', text)
        return aidlc.check(self.spec, 'verified')

    def test_passes(self):
        self.assertPasses(self.review(REVIEW))

    def test_review_missing(self):
        self.assertFails(aidlc.check(self.spec, 'verified'), 'review.md: missing')

    def test_checklist_items_must_be_answered_and_must_not_fail(self):
        cases = {
            'checklist item "tests" is missing': REVIEW.replace('- tests: pass — the refund test asserts the returned amount\n', ''),
            'checklist item "standards" failed': REVIEW.replace('standards: pass — no violation', 'standards: fail — long method'),
            '"acceptance: n.a." is only for security': REVIEW.replace('acceptance: pass', 'acceptance: n.a.'),
            '"security: n.a." is only for security, and it says why': REVIEW.replace(
                'security: n.a. — the diff touches no trust boundary', 'security: n.a.'),
        }
        for needle, text in cases.items():
            self.assertFails(self.review(text), needle)

    def test_a_pass_needs_evidence(self):
        """8.6.0: `pass` with nothing after the dash is a rubber stamp: the gate refuses it."""
        for item in ('standards: pass — no violation', 'tests: pass — the refund test asserts the returned amount'):
            name = item.split(':')[0]
            self.assertFails(self.review(REVIEW.replace(item, f'{name}: pass —')), f'"{name}: pass" has no evidence')
            self.assertFails(self.review(REVIEW.replace(item, f'{name}: pass — .')), f'"{name}: pass" has no evidence')

    def test_an_open_blocker_fails_and_an_open_nit_only_warns(self):
        self.assertFails(self.review(REVIEW.replace('- [x] R1 (blocker)', '- [ ] R1 (blocker)')), 'open blocker R1')
        findings = self.review(REVIEW.replace('- [x] R2 (nit)', '- [ ] R2 (nit)'))
        self.assertFalse([m for m in self.fails(findings) if 'R2' in m])
        self.assertTrue(any(level == 'WARN' and 'R2' in m for level, m in findings))

    def test_a_closed_finding_says_how(self):
        self.assertFails(self.review(REVIEW.replace('fixed: guard added in 4f2a1c', 'done')),
                         'none of "fixed:", "cleared:" or "deferred:"')

    def test_a_deferred_finding_closes_but_warns_that_the_owner_decides(self):
        text = REVIEW.replace('fixed: guard added in 4f2a1c', 'deferred: the ticket asks for X, the code does Y; the owner decides')
        findings = self.review(text)
        self.assertPasses(findings)
        self.assertTrue(any(level == 'WARN' and 'owner decision' in m and 'R1' in m for level, m in findings))

    def test_a_blocker_cleared_by_the_specs_own_assumption_or_non_goal_warns(self):
        text = REVIEW.replace('fixed: guard added in 4f2a1c', 'cleared: the spec Non-Goals say a new message is out of scope')
        self.assertTrue(any(level == 'WARN' and 'deferred:' in m for level, m in self.review(text)))
        text = REVIEW.replace('fixed: guard added in 4f2a1c', 'cleared: the test DigitalProfileRestRetryTest asserts it')
        self.assertFalse(any('deferred:' in m for level, m in self.review(text)))

    def test_a_finding_that_is_not_a_checkbox_is_an_open_finding(self):
        self.assertFails(self.review(REVIEW.replace('- [x] R2 (nit)', '- R2 (nit)')), 'R2 is a finding but not a checkbox')

    def test_the_verdict_must_be_approve(self):
        self.assertFails(self.review(REVIEW.replace('Verdict: APPROVE', 'Verdict: REQUEST_CHANGES')), 'REQUEST_CHANGES')
        self.assertFails(self.review(REVIEW.replace('Verdict: APPROVE\n', '')), 'no "Verdict')

    def test_at_most_two_rounds(self):
        self.assertFails(self.review(REVIEW.replace('round: 1', 'round: 3')), 'at most 2 rounds')
        self.assertPasses(self.review(REVIEW.replace('round: 1', 'round: 2')))

    def test_verified_includes_the_earlier_gates(self):
        self.spec_file('review.md', REVIEW)
        self.readme(status='executing', plan_approved_by=None)
        self.assertFails(aidlc.check(self.spec, 'verified'), 'plan_approved_by')

    def test_the_engine_ticks_the_test_criteria_only_when_the_gate_passes(self):
        """A `Verify: test` box is unticked while the gate is evaluated (the advance ticks it) and required afterwards."""
        self.spec_file('review.md', REVIEW)
        self.assertPasses(aidlc.check(self.spec, 'verified'))
        self.assertEqual(self.cli('advance', 'refunds', 'verified')[0], 0)
        self.assertPasses(aidlc.check(self.spec, 'verified'))
        self.assertEqual(self.cli('advance', 'refunds', 'executing', '--back', '--reason', 'x')[0], 0)
        self.readme(status='verified')  # a stage set by hand grants nothing: the unticked box now fails
        self.assertFails(aidlc.check(self.spec, 'verified'), 'is not ticked')


class IntegratedGateTest(Base):
    def test_passes(self):
        self.integrated_ready()
        self.assertPasses(aidlc.check(self.spec, 'integrated'))

    def test_needs_stage_verified(self):
        self.integrated_ready()
        self.readme(status='executing')
        self.assertFails(aidlc.check(self.spec, 'integrated'), 'stage is executing')

    def test_an_unresolved_deferred_finding_blocks_integrating(self):
        self.integrated_ready()
        deferred = REVIEW.replace('fixed: guard added in 4f2a1c', 'deferred: the owner decides the notification text')
        self.spec_file('review.md', deferred)
        self.assertFails(aidlc.check(self.spec, 'integrated'), 'owner decision')
        self.spec_file('review.md', deferred + 'resolved: owner chose the text on 2026-11-30')
        self.assertFails(aidlc.check(self.spec, 'integrated'), 'owner decision')
        self.spec_file('review.md', REVIEW.replace(
            'fixed: guard added in 4f2a1c', 'deferred: the owner decides the notification text — resolved: owner chose it'))
        self.assertPasses(aidlc.check(self.spec, 'integrated'))

    def test_integrate_md_structure(self):
        self.integrated_ready()
        cases = {
            'decision is NO': SHIP.replace('decision: GO', 'decision: NO'),
            '"## Rollback" is missing': SHIP.replace('## Rollback\nRevert the merge commit.\n', ''),
            '"## Post-release verification" is missing': SHIP.replace(
                '## Post-release verification\nSmoke test the refund endpoint.\n', ''),
        }
        for needle, text in cases.items():
            self.spec_file('integrate.md', text)
            self.assertFails(aidlc.check(self.spec, 'integrated'), needle)

    def test_ci_comes_from_the_provider_not_from_the_sentence(self):
        self.integrated_ready()
        self.pin(ci='required')
        self.assertFails(aidlc.check(self.spec, 'integrated'), 'no CI result')
        self.fake_gh('build\tfail\t1m\nlint\tpass\t10s\n')
        self.assertFails(aidlc.check(self.spec, 'integrated'), 'CI is not green')
        self.fake_gh('build\tpass\t1m\nlint\tpass\t10s\n')
        self.assertPasses(aidlc.check(self.spec, 'integrated'))

    def test_a_waived_ci_takes_the_sentence_at_its_word(self):
        self.integrated_ready()
        self.spec_file('integrate.md', SHIP.replace('CI: green', 'CI: red'))
        self.assertFails(aidlc.check(self.spec, 'integrated'), 'CI is not green')

class IntegratedNeedsTickedBoxesTest(Base):
    def test_an_unticked_test_criterion_blocks_integrated_even_with_review_md(self):
        self.integrated_ready()
        text = (self.spec / 'spec.md').read_text().replace('- [x] RFD-1:', '- [ ] RFD-1:')
        self.spec_file('spec.md', text)
        self.assertFails(aidlc.check(self.spec, 'integrated'), 'is not ticked')


class LearnedGateTest(Base):
    """The book's Learn phase: five answers after the merge. The earlier gates (CI of a merged PR) are not re-run."""

    def ready(self):
        self.integrated_ready()
        self.readme(status='integrated')
        self.spec_file('learn.md', LEARN)

    def test_passes(self):
        self.ready()
        self.assertPasses(aidlc.check(self.spec, 'learned'))

    def test_needs_learn_md_and_stage_integrated(self):
        self.ready()
        (self.spec / 'learn.md').unlink()
        self.assertFails(aidlc.check(self.spec, 'learned'), 'learn.md: missing')
        self.spec_file('learn.md', LEARN)
        self.readme(status='verified')
        self.assertFails(aidlc.check(self.spec, 'learned'), 'stage is verified')

    def test_each_of_the_five_answers_is_needed(self):
        self.ready()
        for label in ('Spec', 'Plan', 'Checks', 'Rules', 'Next'):
            lines = [l for l in LEARN.splitlines() if not l.startswith(f'- {label}:')]
            self.spec_file('learn.md', '\n'.join(lines) + '\n')
            self.assertFails(aidlc.check(self.spec, 'learned'), f'the "{label}:" answer is missing')
        self.spec_file('learn.md', LEARN.replace('- Next: partial refunds.', '- Next:'))
        self.assertFails(aidlc.check(self.spec, 'learned'), 'the "Next:" answer is empty')

    def test_a_placeholder_or_an_empty_shrug_is_not_an_answer(self):
        self.ready()
        for bad in ('<answer>', 'n/a', 'None.', 'TBD', 'nothing'):
            self.spec_file('learn.md', LEARN.replace('- Checks: none wrong.', f'- Checks: {bad}'))
            self.assertTrue(any('"Checks:" answer' in m for m in self.fails(aidlc.check(self.spec, 'learned'))), bad)
        self.spec_file('learn.md', LEARN.replace('- Checks: none wrong.', '- Checks: use Vec<T> here, the done-checks held.'))
        self.assertPasses(aidlc.check(self.spec, 'learned'))

    def test_it_does_not_ask_the_provider_for_ci_after_the_merge(self):
        self.ready()
        self.pin(ci='required')  # no gh and no PR any more: the integrated gate would fail with "no CI result"
        self.assertPasses(aidlc.check(self.spec, 'learned'))

    def test_unpromoted_docs_warn(self):
        self.ready()
        findings = aidlc.check(self.spec, 'learned')
        self.assertTrue(any(level == 'WARN' and 'docs_promoted' in m for level, m in findings))
        self.readme(status='integrated', docs_promoted='2026-12-08')
        self.assertFalse(any('docs_promoted' in m for level, m in aidlc.check(self.spec, 'learned')))

    def test_the_stage_advances_to_learned(self):
        self.ready()
        code, out, err = self.cli('advance', 'refunds', 'learned')
        self.assertEqual(code, 0, out + err)
        self.assertIn('status: learned', (self.spec / 'README.md').read_text())


class AdvanceTest(Base):
    def test_one_stage_at_a_time(self):
        self.specified_ready()
        self.assertEqual(self.cli('advance', 'refunds', 'planned')[0], 2)
        code, out, _ = self.cli('advance', 'refunds', 'specified')
        self.assertEqual(code, 0, out)
        self.assertIn('status: specified', (self.spec / 'README.md').read_text())

    def test_the_full_lifecycle(self):
        """The book's six phases, in order: specify, plan, execute, verify, integrate, learn."""
        self.integrated_ready()
        code, out, err = self.cli('advance', 'refunds', 'integrated')
        self.assertEqual(code, 0, out + err)
        self.assertIn('status: integrated', (self.spec / 'README.md').read_text())
        self.spec_file('learn.md', LEARN)
        code, out, err = self.cli('advance', 'refunds', 'learned')
        self.assertEqual(code, 0, out + err)
        self.assertIn('status: learned', (self.spec / 'README.md').read_text())
        self.assertEqual(self.cli('advance', 'refunds', 'implemented')[0], 2)  # no such stage
        self.assertEqual(self.cli('advance', 'refunds', 'reviewed')[0], 2)  # review is part of verify

    def test_a_failing_gate_does_not_move_the_stage(self):
        self.specified_ready(approved_by=None)
        code, out, _ = self.cli('advance', 'refunds', 'specified')
        self.assertEqual(code, 1)
        self.assertIn('approved_by', out)
        self.assertIn('status: proposed', (self.spec / 'README.md').read_text())

    def test_back_needs_a_reason_and_voids_the_approvals(self):
        self.planned_ready()
        self.readme(status='planned')
        self.assertEqual(self.cli('advance', 'refunds', 'specified', '--back')[0], 2)
        self.assertEqual(self.cli('advance', 'refunds', 'specified', '--back', '--reason', 'plan rework')[0], 0)
        text = (self.spec / 'README.md').read_text()
        self.assertNotIn('plan_approved_by: Tea', text)
        self.assertIn('\napproved_by: Tea', text)
        self.assertEqual(self.cli('advance', 'refunds', 'proposed', '--back', '--reason', 'spec rework')[0], 0)
        self.assertNotIn('approved_by: Tea', (self.spec / 'README.md').read_text())
        self.assertEqual(self.cli('advance', 'refunds', 'specified')[0], 1)  # it needs a new approval

    def test_a_status_outside_the_loop_fails(self):
        self.specified_ready()
        self.readme(status='abandoned')
        self.assertFails(aidlc.check(self.spec, 'specified'), 'status: abandoned is not an AIDLC stage')

class ApproveTest(Base):
    def test_approve_records_the_spec_approval(self):
        self.readme(approved_by='')
        self.spec_file('spec.md', SPEC)
        code, out, _ = self.cli('approve', 'refunds', '--by', 'Tea')
        self.assertEqual(code, 0, out)
        text = (self.spec / 'README.md').read_text()
        self.assertRegex(text, r'\napproved_by: Tea \(\d{4}-\d\d-\d\d\)')
        self.assertIn('plan_approved_by: Tea (2026-11-19)', text)  # the plan's is untouched

    def test_approve_plan_records_the_plan_approval(self):
        self.readme(plan_approved_by='')
        self.spec_file('spec.md', SPEC)
        self.spec_file('tasks.md', TASKS)
        self.assertEqual(self.cli('approve', 'refunds', '--plan', '--by', 'Tea')[0], 2)  # no plan.md yet
        self.spec_file('plan.md', PLAN)
        self.assertEqual(self.cli('approve', 'refunds', '--plan', '--by', 'Tea')[0], 0)
        self.assertRegex((self.spec / 'README.md').read_text(), r'plan_approved_by: Tea \(\d{4}-\d\d-\d\d\)')

    def test_a_delegated_approval_says_nobody_read_it(self):
        self.readme(approved_by='')
        self.spec_file('spec.md', SPEC)
        self.assertEqual(self.cli('approve', 'refunds', '--by', 'Tea', '--delegated')[0], 0)
        self.assertIn('\napproved_by: Tea (delegated in request)', (self.spec / 'README.md').read_text())

    def test_there_must_be_something_to_approve(self):
        self.readme()
        self.assertEqual(self.cli('approve', 'refunds', '--by', 'Tea')[0], 2)
        self.assertEqual(self.cli('approve', 'refunds', '--plan', '--by', 'Tea')[0], 2)


class InitTest(Base):
    def test_init_writes_the_readme_and_the_spec(self):
        code, out, _ = self.cli('init', 'payouts', '--key', 'PAY')
        self.assertEqual(code, 0, out)
        folder = self.repo / 'docs' / 'specs' / 'payouts'
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ['README.md', 'spec.md'])
        for heading in ('## Goal', '## Acceptance Criteria', '## Non-Goals'):
            self.assertIn(heading, (folder / 'spec.md').read_text())
        readme = (folder / 'README.md').read_text()
        self.assertIn('approved_by:', readme)
        self.assertIn('plan_approved_by:', readme)
        self.assertNotIn('ledger', readme)

    def test_init_refuses_bad_keys_slugs_and_duplicates(self):
        self.assertEqual(self.cli('init', 'payouts', '--key', 'pay')[0], 2)
        self.assertEqual(self.cli('init', 'Bad Slug', '--key', 'PAY')[0], 2)
        self.assertEqual(self.cli('init', 'payouts', '--key', 'PAY')[0], 0)
        self.assertEqual(self.cli('init', 'payouts', '--key', 'PAY')[0], 2)
        self.assertEqual(self.cli('init', 'other', '--key', 'PAY')[0], 2)


class StatusAndResolutionTest(Base):
    def setUp(self):
        super().setUp()
        self.specified_ready()
        self.payouts = self.repo / 'svc' / 'docs' / 'specs' / 'payouts'
        self.readme(spec=self.payouts, key='PAY', status='specified')
        self.old = self.repo / 'docs' / 'specs' / 'old-thing'
        self.readme(spec=self.old, key='OLD', status='learned')

    def test_status_over_several_specs(self):
        items = {i['slug']: i for i in aidlc.status(self.repo)}
        self.assertEqual(set(items), {'refunds', 'payouts', 'old-thing'})
        self.assertEqual(items['refunds']['path'], 'docs/specs/refunds')
        self.assertEqual((items['refunds']['stage'], items['refunds']['next'], items['refunds']['passes']),
                         ('proposed', 'specified', True))
        self.assertEqual(items['payouts']['path'], 'svc/docs/specs/payouts')
        self.assertFalse(items['payouts']['passes'])
        self.assertTrue(any('tasks.md' in b for b in items['payouts']['blockers']))
        self.assertEqual((items['old-thing']['next'], items['old-thing']['passes']), (None, None))
        code, payload = self.cli_json('status')
        self.assertEqual((code, len(payload['specs'])), (0, 3))


    def test_slug_and_path_resolution(self):
        self.assertEqual(aidlc.resolve_spec(self.repo, 'refunds')[0], self.spec)
        self.assertEqual(aidlc.resolve_spec(self.repo, 'docs/specs/refunds')[0], self.spec)
        self.assertIsNone(aidlc.resolve_spec(self.repo, 'nope')[0])
        self.readme(spec=self.repo / 'other' / 'docs' / 'specs' / 'refunds', key='RFX')
        self.assertIsNone(aidlc.resolve_spec(self.repo, 'refunds')[0])
        code, _, err = self.cli('check', 'refunds')
        self.assertEqual(code, 2)
        self.assertIn('ambiguous', err)

    def test_check_exit_codes(self):
        self.assertEqual(self.cli('check', 'refunds')[0], 0)
        self.assertEqual(self.cli('check', 'payouts')[0], 1)
        self.assertEqual(self.cli('check', 'refunds', '--to', 'nonsense')[0], 2)


    def test_specs_at_any_depth_untracked_included_ignored_excluded(self):
        deep = self.repo / 'platform' / 'svc' / 'docs' / 'specs' / 'deep-one'
        self.readme(spec=deep, key='DEP')
        self.readme(spec=self.repo / 'ignored' / 'docs' / 'specs' / 'hidden', key='HID')
        self.assertEqual(aidlc.resolve_spec(self.repo, 'deep-one')[0], deep)
        self.assertIsNone(aidlc.resolve_spec(self.repo, 'hidden')[0])
        self.readme(spec=deep, key='RFD')
        self.assertFails(aidlc.check(self.spec, 'specified'), 'platform/svc/docs/specs/deep-one')

    def test_specs_for_branch_returns_any_status(self):
        self.readme(status='integrated', branch='feat/refunds')
        self.assertEqual(aidlc.specs_for_branch(self.repo, 'feat/refunds'), [self.spec])

    def test_repo_option_is_normalized_to_the_top_level(self):
        code, payload = self.cli_json('status', '--repo', self.repo / 'src')
        self.assertEqual(code, 0)
        self.assertEqual(self.cli('check', 'refunds', '--repo', self.repo / 'src')[0], 0)

    def test_filesystem_fallback_outside_git(self):
        folder = self.base / 'plain'
        self.readme(spec=folder / 'a' / 'b' / 'docs' / 'specs' / 'x', key='XX')
        self.readme(spec=folder / 'node_modules' / 'p' / 'docs' / 'specs' / 'y', key='YY')
        self.assertEqual([i['slug'] for i in aidlc.status(folder)], ['x'])


class RobustnessTest(Base):
    def test_malformed_files_are_findings_not_tracebacks(self):
        self.tasks_done()
        (self.spec / 'spec.md').write_bytes(b'# x\n\xff\xfe broken\n')
        self.assertFails(aidlc.check(self.spec, 'verified'), 'docs/specs/refunds/spec.md')

    def test_readme_without_frontmatter(self):
        self.spec_file('README.md', '# refunds\n')
        self.assertFails(aidlc.check(self.spec, 'specified'), 'README.md:1: no frontmatter')
        self.readme(status='drafting')
        self.assertFails(aidlc.check(self.spec), 'not an AIDLC stage')

    def test_findings_use_repo_relative_paths(self):
        self.specified_ready(approved_by='')
        for _, message in aidlc.check(self.spec, 'specified'):
            self.assertNotIn(str(self.base), message)

    def test_every_command_prints_json(self):
        self.tasks_done()
        commands = [('status',), ('check', 'refunds'), ('next', 'refunds'),
                    ('verify', 'refunds'), ('advance', 'refunds', 'verified'), ('init', 'payouts', '--key', 'PAY'),
                    ('approve', 'refunds', '--by', 'Tea'), ('check', 'nope')]
        for argv in commands:
            code, payload = self.cli_json(*argv)
            self.assertIn(code, (0, 1, 2), argv)
            self.assertEqual((payload['command'], payload['exit']), (argv[0], code), argv)
        self.assertIn('error', self.cli_json('check', 'nope')[1])

if __name__ == '__main__':
    unittest.main()
