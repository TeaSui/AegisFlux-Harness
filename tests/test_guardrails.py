"""8.5.0: the pinned verify command declares its deterministic guardrails (lint, secrets, mutation).

The book's Layer 1 is a menu; the plugin makes the three that cost nothing to name explicit: each is a tool token that
appears in `verify.cmd`, or `none — <reason>`. A missing declaration warns (older configs still work); a declared tool
that is not in the command fails. Run: python3 -m unittest tests.test_guardrails -v
"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_aidlc import Base, aidlc  # noqa: E402
from test_proof import ConfigCase  # noqa: E402

CMD = './gradlew spotlessCheck test pitest && gitleaks dir .'


def parse(guardrails=None, cmd=CMD):
    verify = {'tiers': {'fast': {'cmd': cmd, 'junit': 'build/test-results/**/*.xml'}}}
    if guardrails is not None:
        verify['guardrails'] = guardrails
    return aidlc.parse_config(json.dumps({'schema': 1, 'verify': verify}), '.aidlc.json')


def levels(findings, level):
    return [m for lv, m in findings if lv == level]


class GuardrailConfigTest(unittest.TestCase):
    def test_no_declaration_warns_naming_the_three(self):
        config, findings = parse()
        (warning,) = levels(findings, 'WARN')
        for name in ('lint', 'secrets', 'mutation'):
            self.assertIn(name, warning)
        self.assertEqual(levels(findings, 'FAIL'), [])
        self.assertEqual(config['guardrails'], {})

    def test_declared_tools_that_appear_in_the_command_are_accepted(self):
        config, findings = parse({'lint': 'spotlessCheck', 'secrets': 'gitleaks', 'mutation': 'pitest'})
        self.assertEqual(levels(findings, 'WARN') + levels(findings, 'FAIL'), [])
        self.assertEqual(config['guardrails']['mutation'], 'pitest')

    def test_a_declared_tool_missing_from_the_command_fails(self):
        _, findings = parse({'lint': 'checkstyle', 'secrets': 'gitleaks', 'mutation': 'pitest'})
        (fail,) = levels(findings, 'FAIL')
        self.assertIn('guardrails.lint', fail)
        self.assertIn('checkstyle', fail)

    def test_a_waiver_needs_a_reason_and_is_kept(self):
        config, findings = parse({'lint': 'spotlessCheck', 'secrets': 'none — the security-gate hook scans every commit',
                                  'mutation': 'none — too slow for this service, run nightly'})
        self.assertEqual(levels(findings, 'FAIL') + levels(findings, 'WARN'), [])
        self.assertIn('nightly', config['guardrails']['mutation'])
        _, bare = parse({'lint': 'spotlessCheck', 'secrets': 'gitleaks', 'mutation': 'none'})
        self.assertIn('needs a reason', levels(bare, 'FAIL')[0])

    def test_a_missing_one_warns_alone_and_a_wrong_type_fails(self):
        _, findings = parse({'lint': 'spotlessCheck', 'secrets': 'gitleaks'})
        (warning,) = levels(findings, 'WARN')
        self.assertIn('does not declare mutation:', warning)
        _, bad = parse({'lint': 3, 'secrets': 'gitleaks', 'mutation': 'pitest'})
        self.assertTrue(levels(bad, 'FAIL'))
        _, notdict = parse(['lint'])
        self.assertTrue(levels(notdict, 'FAIL'))

    def test_only_whole_words_of_the_command_count(self):
        for cmd, tool in (('gradle splint test', 'lint'), ('echo ok # gitleaks', 'gitleaks'),
                          ('gradle test', 'spotlessCheck')):
            _, findings = parse({'lint': tool, 'secrets': 'none — x', 'mutation': 'none — x'}, cmd=cmd)
            self.assertEqual(len(levels(findings, 'FAIL')), 1, (cmd, tool))
        for cmd, tool in (('./gradlew test && /usr/local/bin/gitleaks dir .', 'gitleaks'),
                          ('npm run lint; npm test', 'npm run lint'), ('make "lint"', 'lint')):
            _, findings = parse({'lint': tool, 'secrets': 'none — x', 'mutation': 'none — x'}, cmd=cmd)
            self.assertEqual(levels(findings, 'FAIL'), [], (cmd, tool))

    def test_an_option_value_is_not_a_tool_and_an_unbalanced_quote_fails_closed(self):
        _, findings = parse({'lint': 'ruff', 'secrets': 'none — x', 'mutation': 'none — x'}, cmd='make --config=/etc/ruff')
        self.assertEqual(len(levels(findings, 'FAIL')), 1)
        _, findings = parse({'lint': 'semgrep', 'secrets': 'none — x', 'mutation': 'none — x'}, cmd="echo 'semgrep")
        self.assertEqual(len(levels(findings, 'FAIL')), 1)

    def test_a_name_under_three_characters_fails(self):
        _, findings = parse({'lint': 'ci', 'secrets': 'none — x', 'mutation': 'none — x'}, cmd='make ci')
        self.assertIn('too short', levels(findings, 'FAIL')[0])

    def test_an_unknown_guardrail_name_fails(self):
        _, findings = parse({'lint': 'spotlessCheck', 'secrets': 'gitleaks', 'mutation': 'pitest', 'sast': 'semgrep'})
        self.assertIn('sast', levels(findings, 'FAIL')[0])


class GuardrailInitTest(Base):
    def test_config_init_writes_the_declarations(self):
        code, out, err = self.cli('config', 'init', '--cmd', CMD, '--junit', 'build/**/*.xml',
                                  '--lint', 'spotlessCheck', '--secrets', 'gitleaks',
                                  '--mutation', 'none — run nightly')
        self.assertEqual(code, 0, out + err)
        data = json.loads((self.repo / '.aidlc.json').read_text())
        self.assertEqual(data['verify']['guardrails'],
                         {'lint': 'spotlessCheck', 'secrets': 'gitleaks', 'mutation': 'none — run nightly'})

    def test_config_init_without_them_still_works_and_says_what_is_missing(self):
        code, out, err = self.cli('config', 'init', '--cmd', CMD, '--junit', 'build/**/*.xml')
        self.assertEqual(code, 0, out + err)
        self.assertNotIn('guardrails', json.loads((self.repo / '.aidlc.json').read_text())['verify'])
        self.assertIn('WARN guardrails not declared: lint, secrets, mutation', out + err)

    def test_config_init_with_an_empty_value_fails_instead_of_skipping_it(self):
        code, out, err = self.cli('config', 'init', '--cmd', CMD, '--junit', 'x', '--lint', '')
        self.assertNotEqual(code, 0, out + err)
        self.assertIn('guardrails.lint', out + err)

    def test_config_init_refuses_a_tool_the_command_does_not_run(self):
        code, out, err = self.cli('config', 'init', '--cmd', 'gradle test', '--junit', 'x', '--lint', 'spotlessCheck')
        self.assertNotEqual(code, 0, out + err)
        self.assertIn('spotlessCheck', out + err)
        self.assertFalse((self.repo / '.aidlc.json').exists())


class GuardrailVerifyTest(ConfigCase):
    def run_verify(self, cmd, guardrails=None):
        self.ready()
        verify = {'tiers': {'fast': {'cmd': cmd, 'junit': 'none — the fixture runner writes no JUnit'}}}
        if guardrails is not None:
            verify['guardrails'] = guardrails
        self.write('.aidlc.json', json.dumps({'schema': 1, 'verify': verify, 'ci': 'none — the fixture has no CI'}))
        return self.cli('verify', 'refunds')

    def test_verify_shows_the_missing_guardrails_as_a_warning(self):
        code, out, err = self.run_verify('true')
        self.assertEqual(code, 0, out + err)
        self.assertRegex(out + err, r'WARN [^\n]*"verify.guardrails" does not declare lint, secrets, mutation')

    def test_verify_fails_when_a_declared_tool_is_not_in_the_command(self):
        code, out, err = self.run_verify('true', {'lint': 'spotlessCheck', 'secrets': 'none — hook',
                                                  'mutation': 'none — nightly'})
        self.assertEqual(code, 1, out + err)
        self.assertIn('guardrails.lint', out)

    def test_a_waived_guardrail_is_named_in_the_verify_report(self):
        code, out, err = self.run_verify('true', {'lint': 'none — generated code only', 'secrets': 'none — hook',
                                                  'mutation': 'none — nightly'})
        self.assertEqual(code, 0, out + err)
        self.assertIn('Lint is waived (generated code only)', out + err)

    def test_the_ship_claims_name_a_waived_guardrail_and_only_then(self):
        config = {'cmd': 'true', 'guardrails': {'lint': 'eslint', 'secrets': 'none — the hook scans', 'mutation': 'pitest'},
                  'source': 'main', 'label': '.aidlc.json'}
        lines = aidlc._waivers(config)
        self.assertIn('Secrets scan is waived (the hook scans)', lines)
        self.assertEqual([l for l in lines if 'waived' in l], ['Secrets scan is waived (the hook scans)'])
        config['guardrails'] = {'lint': 'eslint'}
        self.assertEqual([l for l in aidlc._waivers(config) if 'waived' in l], [])


if __name__ == '__main__':
    unittest.main()
