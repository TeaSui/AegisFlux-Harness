"""Exercise both host boundaries with stand-in CLIs. No network or real credentials."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


PLUGIN = Path(__file__).resolve().parents[1] / 'plugins' / 'aegisops-harness'
LAUNCH = PLUGIN / 'scripts' / 'deepseek.py'
REVIEW = PLUGIN / 'scripts' / 'codex-review.py'
FLASH, PRO = 'deepseek-flash', 'deepseek-v4-pro'
SELECTOR = 'AEGISOPS_DEEPSEEK_REVIEW_MODEL'
KEY = 'synthetic-test-value'
STUB = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
env = dict(os.environ)
key = env.pop('DEEPSEEK_API_KEY', None) or env.get('ANTHROPIC_AUTH_TOKEN')
if 'ANTHROPIC_AUTH_TOKEN' in env:
    env['ANTHROPIC_AUTH_TOKEN'] = env['ANTHROPIC_AUTH_TOKEN'] == 'synthetic-test-value'
Path('called').write_text(json.dumps([args, env, key == 'synthetic-test-value']))
if '--output-last-message' in args:
    Path(args[args.index('--output-last-message') + 1]).write_text(env.get('REPORT', ''))
if 'FAIL' in env:
    print(key, file=sys.stderr)
    sys.exit(17)
"""


class ProviderCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.called = self.root / 'called'
        # Never fall through to a real CLI on the developer's PATH, even in missing-host tests.
        (self.root / 'python3').symlink_to(sys.executable)
        self.env = {'PATH': str(self.root),
                    'HOME': str(self.root), 'DEEPSEEK_API_KEY': KEY}
        for name in ('claude', 'codex'):
            script = self.root / name
            script.write_text(STUB)
            script.chmod(0o755)

    def invoke(self, *args, expected=0):
        if self.called.exists():
            self.called.unlink()
        result = subprocess.run([sys.executable, *args], env=self.env, cwd=self.root,
                                capture_output=True, text=True, timeout=15)
        self.assertNotIn(KEY, result.stdout + result.stderr)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        if not self.called.exists():
            self.assertNotEqual(expected, 0)
            return None
        argv, env, authenticated = json.loads(self.called.read_text())
        self.assertNotIn(KEY, str(argv))
        self.assertTrue(authenticated)
        return argv, env

    def assert_provider(self, argv, model):
        self.assertEqual(argv[argv.index('--model') + 1], model)
        options = dict(argv[i+1].split('=', 1) for i, arg in enumerate(argv) if arg == '-c')
        provider = options['model_provider'].strip('"')
        table = options['model_providers.' + provider].replace(' ', '')
        self.assertIn('base_url="https://api.deepseek.com/"', table)
        self.assertIn('wire_api="responses"', table)
        self.assertIn('env_key="DEEPSEEK_API_KEY"', table)
        catalog = json.loads(Path(json.loads(options['model_catalog_json'])).read_text())
        entry, = [m for m in catalog['models'] if m['slug'] == model]
        self.assertEqual(entry['apply_patch_tool_type'], 'freeform')
        self.assertFalse(entry['prefer_websockets'])


class LaunchTest(ProviderCase):
    def test_dsk_1_claude(self):
        self.env.update(ANTHROPIC_API_KEY='unrelated', CLAUDE_CODE_OAUTH_TOKEN='unrelated',
                        CLAUDE_CODE_USE_BEDROCK='1', ANTHROPIC_BASE_URL='https://example.invalid')
        args, env = self.invoke(LAUNCH, 'claude', '--review-model', PRO)
        self.assertEqual(args[args.index('--plugin-dir') + 1], str(PLUGIN))
        self.assertEqual(env['ANTHROPIC_BASE_URL'], 'https://api.deepseek.com/anthropic')
        self.assertTrue(env['ANTHROPIC_AUTH_TOKEN'])
        for name in ('ANTHROPIC_API_KEY', 'CLAUDE_CODE_OAUTH_TOKEN', 'CLAUDE_CODE_USE_BEDROCK'):
            self.assertNotIn(name, env)
        self.assertEqual(env['ANTHROPIC_MODEL'], FLASH + '[1m]')
        self.assertEqual(env['CLAUDE_CODE_SUBAGENT_MODEL'], PRO)
        self.assertEqual(env['ANTHROPIC_DEFAULT_SONNET_MODEL'], PRO + '[1m]')
        self.assertEqual(env['ANTHROPIC_DEFAULT_HAIKU_MODEL'], FLASH)

    def test_dsk_2_package_loads_the_codex_adapter(self):
        target = self.root / 'local marketplace'
        build = PLUGIN.parents[1] / 'tools' / 'package-codex.py'
        subprocess.run([sys.executable, build, target], cwd=self.root, check=True, capture_output=True)
        marketplace = json.loads((target / '.agents/plugins/marketplace.json').read_text())
        bundle = target / marketplace['plugins'][0]['source']['path']
        self.assertFalse((bundle / 'plugin.json').exists())
        manifest = json.loads((bundle / '.codex-plugin/plugin.json').read_text())
        self.assertIn('$aidlc', (bundle / manifest['skills'] / 'aidlc/SKILL.md').read_text())
        self.assertTrue((bundle / manifest['hooks']).is_file())

    def test_dsk_2_codex(self):
        settings = self.root / '.codex' / 'config.toml'
        settings.parent.mkdir()
        settings.write_text('model_provider = "openai"\n')
        for model in (PRO, FLASH):
            args, env = self.invoke(LAUNCH, 'codex', '--model', model)
            self.assert_provider(args, model)
            self.assertEqual(env[SELECTOR], model)
            self.assertIn(f'shell_environment_policy.set.{SELECTOR}="{model}"', args)
            self.assertEqual(env['AEGISOPS_HARNESS_PLUGIN_ROOT'], str(PLUGIN))
            self.assertEqual(settings.read_text(), 'model_provider = "openai"\n')
        self.assertFalse((self.root / '.claude').exists())


class ReviewTest(ProviderCase):
    def setUp(self):
        super().setUp()
        (self.root / '.git').mkdir()
        spec = self.root / 'docs' / 'specs' / 'demo'
        spec.mkdir(parents=True)
        (spec / 'spec.md').write_text('# Test')

    @staticmethod
    def report(mode, verdict):
        if mode == 'readiness':
            heading, checks = 'Readiness', ('criteria', 'plan', 'tasks')
        else:
            heading, checks = 'Checklist', ('acceptance', 'standards', 'tests')
        lines = [f'## {heading}', *(f'- {check}: pass — spec.md:1' for check in checks),
                 '- security: n.a. — no trust boundary', '## Findings', 'No findings.', f'Verdict: {verdict}']
        return '\n'.join(lines)

    def test_dsk_3_review(self):
        self.env['REPORT'] = self.report('review', 'APPROVE')
        args, _ = self.invoke(REVIEW, 'demo')
        self.assertNotIn('--model', args)
        self.assertNotIn('-c', args)
        _, self.env = self.invoke(LAUNCH, 'codex', '--review-model', PRO)
        self.env['DEEPSEEK_API_KEY'] = KEY
        for mode, verdict in (('review', 'APPROVE'), ('readiness', 'READY')):
            self.env['REPORT'] = self.report(mode, verdict)
            args, _ = self.invoke(REVIEW, 'demo', '--mode', mode)
            self.assert_provider(args, PRO)
            self.assertEqual(args[0], 'exec')
            self.assertEqual(args[args.index('--sandbox') + 1], 'read-only')
            self.assertIn('--ephemeral', args)
            self.env['REPORT'] = 'No verdict'
            self.invoke(REVIEW, 'demo', '--mode', mode, expected=2)

    def test_dsk_4_errors(self):
        for host in ('claude', 'codex'):
            self.assertIsNone(self.invoke(LAUNCH, host, '--model', 'invalid', expected=2))
            self.env['DEEPSEEK_API_KEY'] = '  '
            self.assertIsNone(self.invoke(LAUNCH, host, expected=2))
            self.env['DEEPSEEK_API_KEY'] = KEY
            (self.root / host).unlink()
            self.assertIsNone(self.invoke(LAUNCH, host, expected=2))
            (self.root / host).write_text(STUB)
            (self.root / host).chmod(0o755)
        self.env[SELECTOR] = 'invalid'
        self.assertIsNone(self.invoke(REVIEW, 'demo', expected=2))
        self.env[SELECTOR] = FLASH
        self.env['REPORT'] = self.report('review', 'APPROVE').replace('spec.md:1', KEY)
        self.invoke(REVIEW, 'demo', expected=2)
        self.env['FAIL'] = '1'
        self.assertIsNotNone(self.invoke(REVIEW, 'demo', expected=2))
        del self.env['DEEPSEEK_API_KEY']
        self.assertIsNone(self.invoke(REVIEW, 'demo', expected=2))
