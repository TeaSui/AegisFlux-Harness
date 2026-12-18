"""8.7.0: project rules live in `.qoder/rules/` (Qoder CLI's own folder), and spec.md has no Contracts section.

`aidlc rules init` writes the skeleton once and never overwrites; `aidlc init` says so when the repo has no rule file;
the reviewer and the stage skills read `.qoder/rules/`. Run: python3 -m unittest tests.test_rules -v
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_aidlc import Base, aidlc  # noqa: E402

PLUGIN = pathlib.Path(__file__).resolve().parent.parent / 'plugins' / 'aegisops-harness'
SKELETON = ('conventions.md', 'do-not-review.md', 'incidents.md')
PLUGIN_RULES = sorted((PLUGIN / 'rules').glob('*.md'))
COPIES = tuple(f'aegisops-{p.name}' for p in PLUGIN_RULES)
FILES = tuple(sorted(SKELETON + COPIES))


def read(*parts):
    return PLUGIN.joinpath(*parts).read_text()


class RulesInitTest(Base):
    def rules(self):
        return self.repo / '.qoder' / 'rules'

    def test_writes_the_skeleton_in_qoder_rules(self):
        code, payload = self.cli_json('rules', 'init')
        self.assertEqual(code, 0, payload)
        self.assertEqual(sorted(p.name for p in self.rules().glob('*.md')), list(FILES))
        self.assertEqual(sorted(payload['files']), list(FILES))

    def test_never_overwrites_a_rule_the_team_wrote(self):
        self.write('.qoder/rules/conventions.md', '# mine\n')
        code, payload = self.cli_json('rules', 'init')
        self.assertEqual(code, 0)
        self.assertEqual((self.rules() / 'conventions.md').read_text(), '# mine\n')
        self.assertNotIn('conventions.md', payload['files'])
        self.assertEqual(self.cli_json('rules', 'init')[1]['files'], [])

    def test_the_skeleton_teaches_a_rule_as_a_lesson_not_a_ban(self):
        self.cli('rules', 'init')
        text = (self.rules() / 'conventions.md').read_text()
        self.assertIn('why', text.lower())
        self.assertIn('instead', text.lower())

    def test_init_of_a_spec_points_at_missing_rules(self):
        code, out, err = self.cli('init', 'refunds', '--key', 'RFD')
        self.assertEqual(code, 0, err)
        self.assertIn('aidlc rules init', out)
        self.cli('rules', 'init')
        code, out, err = self.cli('init', 'payouts', '--key', 'PAY')
        self.assertNotIn('aidlc rules init', out)

    def test_a_rules_folder_with_a_rule_file_counts_as_present(self):
        self.write('.qoder/rules/anything.md', '# x\n')
        code, out, err = self.cli('init', 'refunds', '--key', 'RFD')
        self.assertNotIn('aidlc rules init', out)


class RulesCopyTest(Base):
    """The plugin's rules reach a project as files in its own `.qoder/rules/`, which Qoder CLI loads by itself."""

    def rules(self):
        return self.repo / '.qoder' / 'rules'

    def test_init_copies_each_plugin_rule_with_its_text_and_a_pointer_to_sync(self):
        self.cli('rules', 'init')
        self.assertTrue(PLUGIN_RULES)
        for source in PLUGIN_RULES:
            copy = (self.rules() / f'aegisops-{source.name}').read_text()
            self.assertTrue(copy.startswith(source.read_text().splitlines()[0] + '\n'), source.name)
            self.assertIn('aidlc rules sync', copy)
            self.assertIn(source.read_text().split('\n', 1)[1].strip(), copy, source.name)

    def test_init_does_not_overwrite_a_copy_a_team_edited(self):
        self.write('.qoder/rules/aegisops-authority.md', '# mine\n')
        code, payload = self.cli_json('rules', 'init')
        self.assertEqual((self.rules() / 'aegisops-authority.md').read_text(), '# mine\n')
        self.assertNotIn('aegisops-authority.md', payload['files'])

    def test_sync_refreshes_the_plugin_copies_and_touches_nothing_else(self):
        self.cli('rules', 'init')
        (self.rules() / 'conventions.md').write_text('# the team rule\n')
        (self.rules() / 'aegisops-evidence.md').write_text('# stale\n')
        (self.rules() / 'aegisops-authority.md').unlink()
        code, payload = self.cli_json('rules', 'sync')
        self.assertEqual(code, 0, payload)
        self.assertEqual(sorted(payload['updated']), ['aegisops-authority.md', 'aegisops-evidence.md'])
        self.assertIn('Evidence', (self.rules() / 'aegisops-evidence.md').read_text())
        self.assertEqual((self.rules() / 'conventions.md').read_text(), '# the team rule\n')
        self.assertEqual(self.cli_json('rules', 'sync')[1]['updated'], [])

    def test_a_copy_that_cannot_be_read_is_reported_not_a_crash(self):
        self.cli('rules', 'init')
        (self.rules() / 'aegisops-evidence.md').write_bytes(b'\xff\xfe\x00bad')
        code, out, err = self.cli('init', 'refunds', '--key', 'RFD')
        self.assertEqual(code, 0, err)
        self.assertIn('aidlc rules sync', out)
        code, payload = self.cli_json('rules', 'sync')
        self.assertEqual(code, 0, payload)
        self.assertIn('aegisops-evidence.md', payload['updated'])

    def test_the_rules_are_few_and_short_because_every_session_of_the_project_reads_them(self):
        self.assertLessEqual(sum(p.stat().st_size for p in PLUGIN_RULES), 4608)

    def test_init_of_a_spec_warns_when_the_plugin_rules_are_missing_or_stale(self):
        self.cli('rules', 'init')
        (self.rules() / 'aegisops-evidence.md').write_text('# stale\n')
        code, out, err = self.cli('init', 'refunds', '--key', 'RFD')
        self.assertIn('aidlc rules sync', out)
        self.cli('rules', 'sync')
        code, out, err = self.cli('init', 'payouts', '--key', 'PAY')
        self.assertNotIn('aidlc rules sync', out)


class RulesAreReadTest(unittest.TestCase):
    def test_reviewer_reads_qoder_rules_not_a_review_md_it_never_created(self):
        text = read('agents', 'code-reviewer.md')
        self.assertIn('.qoder/rules/', text)
        self.assertNotIn('`REVIEW.md`, `AGENTS.md`', text)

    def test_stage_skills_name_the_rules_folder(self):
        for stage in ('specify', 'plan', 'execute'):
            self.assertIn('.qoder/rules/', read('skills', stage, 'SKILL.md'), stage)

    def test_readme_and_usage_document_the_command(self):
        self.assertIn('rules init', (PLUGIN.parent.parent / 'README.md').read_text())
        self.assertIn('rules init', (PLUGIN / 'scripts' / 'aidlc.py').read_text())


class NoContractsInSpecTest(Base):
    def test_skills_and_docs_do_not_put_contracts_in_the_spec(self):
        root = PLUGIN.parent.parent
        for path in (PLUGIN / 'skills' / 'specify' / 'SKILL.md', root / 'README.md', root / 'HOW-IT-WORKS.md',
                     PLUGIN / 'references' / 'documentation-layout.md'):
            self.assertNotIn('Contracts, Acceptance', path.read_text(), path.name)
            self.assertNotIn('## Contracts', path.read_text(), path.name)


if __name__ == '__main__':
    unittest.main()
