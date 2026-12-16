"""8.7.0: more than Java. Presets per stack, Rust inline tests and PHPUnit files count as tests, and criterion IDs
are found in Go, Rust and PHP test names. Run: python3 -m unittest tests.test_stacks -v
"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_aidlc import Base, aidlc  # noqa: E402

PLUGIN = pathlib.Path(__file__).resolve().parent.parent / 'plugins' / 'aegisops-harness'
STACKS = ('java', 'node', 'go', 'rust', 'php', 'python')


class StackPresetTest(Base):
    def init(self, *argv):
        return self.cli_json('config', 'init', *argv)

    def test_every_preset_writes_a_config_that_declares_all_three_guardrails(self):
        for stack in STACKS:
            (self.repo / '.aidlc.json').unlink(missing_ok=True)
            code, payload = self.init('--stack', stack)
            self.assertEqual(code, 0, (stack, payload))
            verify = payload['config']['verify']
            self.assertTrue(verify['tiers']['fast']['cmd'] and verify['tiers']['fast']['junit'], stack)
            self.assertEqual(sorted(verify['guardrails']), ['lint', 'mutation', 'secrets'], stack)
            _, findings = aidlc.parse_config((self.repo / '.aidlc.json').read_text(), '.aidlc.json')
            self.assertEqual([m for lv, m in findings if lv in ('FAIL', 'WARN')], [], stack)

    def test_every_preset_runs_mutation_in_the_slow_tier_only(self):
        for stack in STACKS:
            (self.repo / '.aidlc.json').unlink(missing_ok=True)
            code, payload = self.init('--stack', stack)
            self.assertEqual(code, 0, (stack, payload))
            tiers = payload['config']['verify']['tiers']
            tool = payload['config']['verify']['guardrails']['mutation']
            self.assertNotIn(tool, tiers['fast']['cmd'], stack)
            self.assertIn(tool, tiers['slow']['cmd'], stack)
            self.assertTrue(tiers['slow']['junit'].startswith('none —'), stack)

    def test_a_preset_names_the_tools_to_install(self):
        code, out, err = self.cli('config', 'init', '--stack', 'rust')
        self.assertEqual(code, 0, err)
        self.assertIn('nextest', out)
        self.assertIn('install', out.lower())

    def test_an_explicit_flag_beats_the_preset(self):
        code, payload = self.init('--stack', 'go', '--mutation', 'none — no mutation tool chosen yet')
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload['config']['verify']['guardrails']['mutation'].startswith('none'))
        self.assertIn('golangci-lint', payload['config']['verify']['tiers']['fast']['cmd'])

    def test_an_empty_flag_is_not_replaced_by_the_preset(self):
        code, payload = self.init('--stack', 'go', '--lint', '')
        self.assertEqual(code, 2, payload)

    def test_an_unknown_stack_is_a_usage_error(self):
        self.assertEqual(self.cli('config', 'init', '--stack', 'cobol')[0], 2)

    def test_without_a_stack_cmd_and_junit_are_still_required(self):
        self.assertEqual(self.cli('config', 'init')[0], 2)

    def test_the_usage_and_readme_name_the_flag(self):
        self.assertIn('--stack', (PLUGIN / 'scripts' / 'aidlc.py').read_text())
        self.assertIn('--stack', (PLUGIN.parent.parent / 'README.md').read_text())


class TestFilesPerLanguageTest(Base):
    def test_phpunit_files_are_tests_wherever_they_live(self):
        for path in ('tests/FooTest.php', 'src/Service/FooTest.php'):
            self.assertTrue(aidlc.TEST_PATH.search(path), path)
        self.assertFalse(aidlc.TEST_PATH.search('src/Service/Foo.php'))

    def test_rust_inline_tests_trace_a_criterion(self):
        self.write('src/lib.rs', 'pub fn f() {}\n#[cfg(test)]\nmod t {\n    #[test]\n    fn test_rfd_1_rejects() {}\n}\n')
        self.write('src/plain.rs', 'pub fn g() { /* RFD-1 mentioned in prose */ }\n')
        self.commit()
        repo = aidlc.Repo(self.repo)
        self.assertEqual(repo.tests_referencing('RFD-1'), ['src/lib.rs'])

    def test_go_and_php_names_trace_a_criterion(self):
        self.write('pay/refund_test.go', 'func TestRFD_1_rejects(t *testing.T) {}\nfunc TestRFD_10_other(t *testing.T) {}\n')
        self.write('tests/RefundTest.php', 'public function test_rfd_2_pays() {}\n')
        self.commit()
        repo = aidlc.Repo(self.repo)
        self.assertEqual(repo.tests_referencing('RFD-1'), ['pay/refund_test.go'])
        self.assertEqual(repo.tests_referencing('RFD-2'), ['tests/RefundTest.php'])

    def test_a_longer_prefix_is_not_the_criterion(self):
        pattern = aidlc.id_pattern('RFD-1')
        for name in ('TestRFD_1_x', 'Test_RFD_1_x', 'TestRefund_RFD_1', 'test_rfd_1_x', 'RFD-1 rejects'):
            self.assertTrue(pattern.search(name), name)
        for name in ('TestXRFD_1', 'TestRFD_10', 'XRFD-1', 'rfd_1_without_test'):
            self.assertFalse(pattern.search(name), name)


class SkillsTeachPerLanguageNamingTest(unittest.TestCase):
    def test_build_names_the_criterion_in_each_language(self):
        text = (PLUGIN / 'skills' / 'execute' / 'SKILL.md').read_text()
        for needle in ('t.Run("RFD-1', 'fn test_rfd_1_', 'test_rfd_1_', '@DisplayName("RFD-1', "it('RFD-1"):
            self.assertIn(needle, text, needle)

    def test_verify_says_which_stacks_make_the_junit_report(self):
        text = (PLUGIN / 'references' / 'verify-config.md').read_text()
        for needle in ('gotestsum', 'nextest', '--log-junit', 'jest-junit', '--stack'):
            self.assertIn(needle, text, needle)


if __name__ == '__main__':
    unittest.main()
