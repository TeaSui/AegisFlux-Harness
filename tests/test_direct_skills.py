"""8.2.0: skills are model-invocable, aidlc invokes the stages with the Skill tool, the session bootstrap is gone."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGIN = ROOT / 'plugins' / 'aegisops-harness'
STAGES = ('specify', 'plan', 'execute', 'verify', 'integrate', 'learn')  # the book's loop (ch. 6)
SKILLS = sorted((PLUGIN / 'skills').glob('*/SKILL.md'))
USER_COMMANDS = ('approve', 'generate-service-docs', 'upgrade-service-docs')


def head(path):
    return re.match(r'\A---\n(.*?)\n---', path.read_text(), re.S).group(1)


def description(path):
    match = re.search(r'^description:\s*(.*)$', head(path), re.M)
    return match.group(1).strip().strip('"')


class DirectSkillsTest(unittest.TestCase):
    def test_workflow_skills_allow_model_invocation(self):
        self.assertTrue(SKILLS)
        for path in SKILLS:
            if path.parent.name not in USER_COMMANDS:
                self.assertNotIn('disable-model-invocation', head(path), path.parent.name)

    def test_approval_and_docs_commands_stay_user_started(self):
        for name in USER_COMMANDS:
            self.assertIn('disable-model-invocation: true', head(PLUGIN / 'skills' / name / 'SKILL.md'), name)
        self.assertFalse((PLUGIN / 'commands').exists(), 'commands/ is the legacy format: user-started commands are skills')

    def test_aidlc_invokes_each_stage_with_the_skill_tool(self):
        text = (PLUGIN / 'skills' / 'aidlc' / 'SKILL.md').read_text()
        for stage in STAGES:
            self.assertIn(f'`aegisops-harness:{stage}`', text, stage)
        self.assertIn('Skill tool', text)
        self.assertNotIn('Read the stage', text)
        self.assertNotRegex(text, r'skills/\w[\w-]*/SKILL\.md')

    def test_no_skill_tells_the_model_to_read_another_skill_file(self):
        for path in SKILLS:
            self.assertNotRegex(path.read_text(), r'skills/[\w-]+/SKILL\.md', path.parent.name)
        for name in ('execute', 'fix'):
            self.assertIn('`aegisops-harness:test-driven-development`', (PLUGIN / 'skills' / name / 'SKILL.md').read_text())

    def test_the_evidence_rule_survives_in_review(self):
        self.assertIn('file:line', (PLUGIN / 'skills' / 'verify' / 'SKILL.md').read_text())

    def test_descriptions_are_one_line_of_about_thirty_words(self):
        for path in SKILLS:
            text = description(path)
            self.assertLessEqual(len(text.split()), 32, '%s: %s' % (path.parent.name, text))
            self.assertEqual(len(re.findall(r'^description:', head(path), re.M)), 1)

    def test_stage_descriptions_say_they_run_only_on_request(self):
        for stage in STAGES:
            text = description(PLUGIN / 'skills' / stage / 'SKILL.md')
            self.assertIn('only when', text, stage)
            self.assertIn('/aegisops-harness:aidlc', text, stage)

    def test_8_4_2_the_spec_is_not_written_before_the_questions_are_answered(self):
        text = (PLUGIN / 'skills' / 'specify' / 'SKILL.md').read_text()
        self.assertIn('draft nothing until the rounds end', text)
        self.assertNotIn('draft with your recommended answer', text)

    def test_8_4_2_the_plan_reads_how_the_code_handles_the_concern_first(self):
        self.assertIn('how the existing code handles', (PLUGIN / 'skills' / 'plan' / 'SKILL.md').read_text())

    def test_8_4_2_build_keeps_spec_and_plan_and_records_choices_in_the_commit(self):
        text = (PLUGIN / 'skills' / 'execute' / 'SKILL.md').read_text()
        self.assertIn('Never edit spec.md or plan.md', text)
        self.assertIn('stop and report what you tried', text)
        self.assertIn("task's commit message", text)


    def test_8_4_2_the_skills_agree_on_where_the_spec_questions_are_asked(self):
        spec = (PLUGIN / 'skills' / 'specify' / 'SKILL.md').read_text()
        aidlc = (PLUGIN / 'skills' / 'aidlc' / 'SKILL.md').read_text()
        step6 = spec[spec.index('5. **Approval stop'):spec.index('Next: `/aegisops-harness:plan`')]
        self.assertIn('/aegisops-harness:approve <slug>', step6)
        self.assertNotIn('--delegated', step6)
        self.assertIn('`specify` steps 3 and 5', aidlc)
        self.assertNotIn('`specify` step 5,', aidlc)

    def test_8_4_2_pasted_and_delegated_specs_have_a_defined_path(self):
        step3 = (PLUGIN / 'skills' / 'specify' / 'SKILL.md').read_text().split('3. **Interview')[1].split('\n4. ')[0]
        self.assertIn('rounds only for the gaps', step3)
        self.assertIn('skips the rounds', step3)
        self.assertIn('becomes an `Assumption:`', step3)

class EvidenceAndCourseCorrectionTest(unittest.TestCase):
    """8.6.0: zero findings still needs evidence; a spec that is wrong is amended through approval, not edited in place."""

    def text(self, *parts):
        return PLUGIN.joinpath(*parts).read_text()

    def test_reviewer_names_evidence_for_every_pass_and_a_clean_review(self):
        text = self.text('agents', 'code-reviewer.md')
        self.assertIn('A `pass` with no evidence is a rubber stamp', text)
        self.assertRegex(text, r'file:line or the test')

    def test_review_skill_sends_an_evidence_free_clean_review_back(self):
        text = self.text('skills', 'verify', 'SKILL.md')
        self.assertIn('goes back to the reviewer once', text)
        self.assertIn('names its evidence', text)

    def test_build_amends_a_wrong_spec_through_approval(self):
        text = self.text('skills', 'execute', 'SKILL.md')
        self.assertIn('references/amend-spec.md', text)
        self.assertIn('advance <f> proposed --back --reason', text + (PLUGIN / 'references' / 'amend-spec.md').read_text())
        self.assertIn('Never edit spec.md or plan.md in place', text)

    def test_plan_gets_a_readiness_review_before_the_approval_stop(self):
        plan = self.text('skills', 'plan', 'SKILL.md')
        self.assertIn('Readiness review', plan)
        self.assertLess(plan.index('Readiness review'), plan.index('**Approval stop'))
        self.assertIn('mode: readiness', plan)
        self.assertIn('Only on delegated input', plan)
        self.assertIn('references/readiness-review.md', self.text('agents', 'code-reviewer.md'))
        mode = (PLUGIN / 'references' / 'readiness-review.md').read_text()
        for item in ('criteria', 'plan', 'tasks'):
            self.assertIn(f'- {item}:', mode, item)
        self.assertIn('Verdict: READY', mode)
        self.assertIn('NOT_READY', mode)

    def test_readiness_mode_reads_no_diff_and_writes_no_review_md(self):
        mode = (PLUGIN / 'references' / 'readiness-review.md').read_text()
        self.assertIn('no diff', mode)
        self.assertIn('not review.md', mode)


if __name__ == '__main__':
    unittest.main()
