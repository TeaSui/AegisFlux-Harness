"""Qoder reads the project index directly."""
import pathlib
import re
import unittest

PLUGIN = pathlib.Path(__file__).resolve().parent.parent / 'plugins' / 'aegisops-harness'


def text(*parts):
    return PLUGIN.joinpath(*parts).read_text()


class AgentsMdTest(unittest.TestCase):
    def test_generate_writes_the_index_last_and_keeps_it_short_and_made_of_pointers(self):
        gen = text('skills', 'generate-service-docs', 'SKILL.md')
        self.assertIn('AGENTS.md', gen)
        self.assertRegex(gen, r'(?i)at most 80 lines')
        self.assertRegex(gen, r'(?i)pointers, not copies|links, never copies')
        # it indexes the other files, so it is written after them
        self.assertLess(gen.index('`troubleshooting.md`'), gen.index('AGENTS.md', gen.index('## 1. Service docs')))

    def test_the_format_names_what_a_session_should_read_first(self):
        layout = text('references', 'documentation-layout.md')
        for needle in ('## Read first', '## Commands', '## Open work', '## Rules', '## Notes'):
            self.assertIn(needle, layout, needle)
        self.assertIn('AGENTS.md', layout.split('## 2. Service scope')[1].split('```')[1])

    def test_upgrade_refreshes_only_the_index_lines_and_keeps_the_teams_notes(self):
        up = text('skills', 'upgrade-service-docs', 'SKILL.md')
        self.assertIn('AGENTS.md', up)
        self.assertRegex(up, r'(?i)never (touch|edit|rewrite)s? `## Notes`|`## Notes`.*(kept|untouched|never)')
        self.assertIn('Open work', up)

    def test_qoder_reads_the_project_index_without_imports(self):
        for skill in ('generate-service-docs', 'upgrade-service-docs'):
            body = text('skills', skill, 'SKILL.md')
            self.assertIn('Qoder CLI reads `AGENTS.md` directly', body)
            self.assertNotIn('@AGENTS.md', body)
            self.assertIn('Preserve existing team instructions', body)

    def test_learn_points_at_the_index_when_a_spec_is_learned(self):
        self.assertIn('AGENTS.md', text('skills', 'learn', 'SKILL.md'))


if __name__ == '__main__':
    unittest.main()
