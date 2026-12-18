"""10.1.0: `config init` with no flags reads the build and pins every kind of test; an existing `.aidlc.json` is not edited
by the agent. Run: python3 -m unittest tests.test_config_autodetect -v
"""
import json
import pathlib
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_aidlc import Base, aidlc  # noqa: E402

PLUGIN = pathlib.Path(__file__).resolve().parent.parent / 'plugins' / 'aegisops-harness'
GUARD = PLUGIN / 'hooks' / 'config-guard.py'
GRADLE = """plugins { id 'java'; id 'com.diffplug.spotless' version '6.0' }
task cucumber(type: Test) { useJUnitPlatform() }
tasks.register('integrationTest', Test) { useJUnitPlatform() }
"""


class AutoDetectTest(Base):
    def init(self, *argv):
        return self.cli_json('config', 'init', *argv)

    def test_cad_1_gradle_with_every_test_task_pins_them_all(self):
        self.write('build.gradle', GRADLE)
        with mock.patch('shutil.which', return_value=None):
            code, payload = self.init('--no-install')
        self.assertEqual(code, 0, payload)
        verify = payload['config']['verify']
        self.assertEqual(verify['tiers']['fast']['cmd'], './gradlew spotlessCheck test cucumber')
        self.assertEqual(verify['tiers']['slow']['cmd'], './gradlew integrationTest')
        self.assertEqual(verify['layers']['integrationtest'], {'pattern': 'test-results/integrationTest/', 'tier': 'slow'})
        self.assertEqual(sorted(verify['layers']), ['cucumber', 'integrationtest', 'test'])

    def test_cad_2_a_tool_the_build_lacks_is_waived_with_the_reason_not_invented(self):
        self.write('build.gradle', GRADLE)
        with mock.patch('shutil.which', return_value=None):
            _, payload = self.init('--no-install')
        guardrails = payload['config']['verify']['guardrails']
        self.assertEqual(guardrails['lint'], 'spotlessCheck')
        self.assertTrue(guardrails['mutation'].startswith('none — pitest'))
        self.assertTrue(guardrails['secrets'].startswith('none — gitleaks'))
        _, findings = aidlc.parse_config((self.repo / '.aidlc.json').read_text(), '.aidlc.json')
        self.assertEqual([m for lv, m in findings if lv == 'FAIL'], [])

    def test_cad_12_a_missing_tool_comes_with_how_to_install_it(self):
        self.write('build.gradle', GRADLE)
        with mock.patch('shutil.which', return_value=None):
            code, out, err = self.cli('config', 'init', '--no-install')
        self.assertEqual(code, 0, err)
        self.assertIn('SUGGEST mutation: add the Gradle plugin', out)
        self.assertIn('SUGGEST secrets: install gitleaks', out)
        self.assertNotIn('SUGGEST lint', out)
        self.assertIn('run `config init` again', out)

    def test_cad_3_pitest_and_gitleaks_on_hand_go_in_the_command(self):
        self.write('build.gradle', GRADLE + "plugins { id 'info.solidsoft.pitest' }\n")
        with mock.patch('shutil.which', return_value='/usr/bin/gitleaks'):
            _, payload = self.init('--no-install')
        verify = payload['config']['verify']
        self.assertIn('gitleaks dir', verify['tiers']['fast']['cmd'])
        self.assertEqual(verify['tiers']['slow']['cmd'], './gradlew integrationTest pitest')

    def test_cad_4_other_stacks_start_from_their_preset(self):
        self.write('package.json', '{}')
        code, payload = self.init()
        self.assertEqual(code, 0, payload)
        self.assertIn('vitest', payload['config']['verify']['tiers']['fast']['cmd'])

    def test_cad_5_an_unknown_stack_is_refused_not_guessed(self):
        code, out, err = self.cli('config', 'init')
        self.assertNotEqual(code, 0)
        self.assertIn('could not tell the stack', out + err)

    def test_cad_6_an_existing_file_is_never_overwritten(self):
        self.write('build.gradle', GRADLE)
        self.write('.aidlc.json', '{"keep": true}')
        code, out, err = self.cli('config', 'init')
        self.assertNotEqual(code, 0)
        self.assertEqual(json.loads((self.repo / '.aidlc.json').read_text()), {'keep': True})

    def test_cad_7_a_test_task_the_file_does_not_run_is_warned(self):
        self.write('build.gradle', GRADLE)
        self.write('.aidlc.json', json.dumps({'schema': 1, 'verify': {'tiers': {'fast': {
            'cmd': './gradlew test', 'junit': 'build/test-results/**/*.xml'}}}}))
        config = aidlc.load_config(aidlc.Repo(self.repo), [self.repo])
        warns = [m for lv, m in config['findings'] if lv == 'WARN' and 'never verified' in m]
        self.assertEqual(len(warns), 1, config['findings'])
        self.assertIn('cucumber', warns[0])
        self.assertIn('integrationTest', warns[0])


class InstallTest(Base):
    def setUp(self):
        super().setUp()
        self.write('build.gradle', "plugins {\n    id 'java'\n}\n")
        self.write('gradlew', '#!/bin/sh\n')
        self.write('src/main/java/com/acme/shop/api/App.java', 'class App {}\n')
        self.calls = []
        patch = mock.patch('aidlc_lib.install.latest', side_effect=lambda name: '9.9.9')
        patch.start()
        self.addCleanup(patch.stop)

    def fake_run(self, code=0):
        def run(argv, cwd, timeout):
            self.calls.append(argv)
            return code, ''
        return run

    def test_cad_13_missing_tools_are_installed_and_run_in_the_suite(self):
        state = {'tools': set()}

        def brew(argv, cwd, timeout):
            self.calls.append(argv)
            if argv[:2] == ['/x/brew', 'install']:
                state['tools'].add('gitleaks')
            return 0, ''
        which = lambda name: '/x/' + name if name == 'brew' or name in state['tools'] else None
        with mock.patch('aidlc_lib.install._run', brew), mock.patch('shutil.which', side_effect=which):
            code, payload = self.cli_json('config', 'init')
        self.assertEqual(code, 0, payload)
        build = (self.repo / 'build.gradle').read_text()
        self.assertIn("id 'com.diffplug.spotless' version", build)
        self.assertIn("id 'info.solidsoft.pitest' version", build)
        self.assertIn("targetClasses = ['com.acme.shop.*']", build)
        self.assertIn("pitestVersion = '9.9.9'", build)
        verify = payload['config']['verify']
        self.assertIn('spotlessCheck test', verify['tiers']['fast']['cmd'])
        self.assertIn('gitleaks dir', verify['tiers']['fast']['cmd'])
        self.assertEqual(verify['tiers']['slow']['cmd'], './gradlew pitest')
        self.assertTrue(verify['tiers']['slow']['junit'].startswith('none — pitest'))
        self.assertIn('mutationThreshold = 50', build)
        _, findings = aidlc.parse_config((self.repo / '.aidlc.json').read_text(), '.aidlc.json')
        self.assertEqual([m for lv, m in findings if lv == 'FAIL'], [])
        self.assertEqual(verify['guardrails'], {'lint': 'spotlessCheck', 'secrets': 'gitleaks', 'mutation': 'pitest'})
        self.assertIn(['/x/brew', 'install', 'gitleaks'], self.calls)

    def test_cad_14_an_install_that_fails_writes_no_file_and_says_why(self):
        original = (self.repo / 'build.gradle').read_text()
        with mock.patch('aidlc_lib.install._run', self.fake_run(code=1)), mock.patch('shutil.which', return_value=None):
            code, out, err = self.cli('config', 'init')
        self.assertNotEqual(code, 0)
        self.assertEqual((self.repo / 'build.gradle').read_text(), original)
        self.assertFalse((self.repo / '.aidlc.json').exists())
        text = out + err
        self.assertIn('wrote nothing', text)
        self.assertIn('spotless was not added', text)
        self.assertIn('gitleaks could not be installed', text)
        self.assertIn('--no-install', text)


class ConfigGuardTest(Base):
    def edit(self, path, tool='Edit', env=None):
        payload = json.dumps({'tool_name': tool, 'tool_input': {'file_path': str(path), 'old_string': 'a', 'new_string': 'b'}})
        return subprocess.run([sys.executable, str(GUARD)], input=payload, capture_output=True, text=True,
                              env={**__import__('os').environ, **(env or {})})

    def test_cad_8_editing_an_existing_config_is_blocked(self):
        path = self.write('.aidlc.json', '{}')
        for tool in ('Edit', 'Write', 'MultiEdit'):
            result = self.edit(path, tool)
            self.assertEqual(result.returncode, 2, tool)
            self.assertIn('does not edit it', result.stderr)

    def test_cad_9_writing_a_new_config_and_other_files_passes(self):
        self.assertEqual(self.edit(self.repo / '.aidlc.json').returncode, 0)
        self.assertEqual(self.edit(self.write('src/x.py', 'a')).returncode, 0)

    def test_cad_10_off_switch_and_bad_input(self):
        path = self.write('.aidlc.json', '{}')
        self.assertEqual(self.edit(path, env={'AEGISOPS_HARNESS_CONFIG_GUARD': 'off'}).returncode, 0)
        bad = subprocess.run([sys.executable, str(GUARD)], input='nope', capture_output=True, text=True)
        self.assertEqual(bad.returncode, 0)

    def test_cad_11_it_is_registered_on_the_file_edit_tools(self):
        hooks = json.loads((PLUGIN / 'hooks' / 'hooks.json').read_text())['hooks']['PreToolUse']
        entry = [e for e in hooks if e['matcher'] == '^(Edit|Write|MultiEdit)$'][0]
        self.assertTrue(any('config-guard.py' in h['command'] for h in entry['hooks']))


if __name__ == '__main__':
    unittest.main()
