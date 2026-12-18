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
        self.result = result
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
    def test_dsk_1_claude_drops_inherited_provider_headers(self):
        self.env['ANTHROPIC_CUSTOM_HEADERS'] = 'x-api-key: previous-provider'
        _, env = self.invoke(LAUNCH, 'claude')
        self.assertNotIn('ANTHROPIC_CUSTOM_HEADERS', env)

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
        # The same DeepSeek launcher also supports Claude from the packaged directory.
        for relative in ('.claude-plugin/plugin.json', 'skills/aidlc/SKILL.md', 'hooks/hooks.json'):
            self.assertEqual((bundle / relative).read_bytes(), (PLUGIN / relative).read_bytes())
        self.assertFalse(list(bundle.rglob('*.pyc')))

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

    def test_dsk_3_review_prompts_are_specific_to_the_stage(self):
        for mode, verdict in (('readiness', 'READY'), ('review', 'APPROVE')):
            with self.subTest(mode=mode):
                self.env['REPORT'] = self.report(mode, verdict)
                args, _ = self.invoke(REVIEW, 'demo', '--mode', mode)
                prompt = args[-1]
                if mode == 'readiness':
                    self.assertIn('## Readiness', prompt)
                    self.assertIn('NOT_READY', prompt)
                    self.assertNotIn('git diff', prompt)
                    self.assertNotIn('REQUEST_CHANGES', prompt)
                else:
                    self.assertIn('git diff origin/main...HEAD', prompt)
                    self.assertIn('## Checklist', prompt)
                    self.assertIn(str(PLUGIN / 'references/security-review/checklist.md'), prompt)
                self.assertIn('AGENTS.md', prompt)
                for token in ('CLAUDE_PLUGIN_ROOT', '.claude/rules/', 'model: sonnet'):
                    self.assertNotIn(token, prompt)

    def test_dsk_3_review_round_two_uses_the_reviewed_commit_and_findings(self):
        self.env['REPORT'] = self.report('review', 'APPROVE')
        args, _ = self.invoke(REVIEW, 'demo', '--base', 'abc1234', '--round', '2')
        self.assertIn('git diff abc1234...HEAD', args[-1])
        self.assertIn('docs/specs/demo/review.md', args[-1])

    def test_dsk_3_review_fix_without_a_spec(self):
        self.env[SELECTOR] = PRO
        self.env['REPORT'] = self.report('review', 'APPROVE')
        bug = 'Preserve the final newline'
        for slug, value in (('demo', bug), ('trim', ''), ('trim', 'one\ntwo')):
            self.assertIsNone(self.invoke(REVIEW, slug, '--mode', 'fix', '--bug', value, expected=2))
        args, _ = self.invoke(REVIEW, 'trim', '--mode', 'fix', '--bug', bug)
        self.assert_provider(args, PRO)
        self.assertIn(bug, args[-1])
        self.assertIn('regression test', args[-1])
        self.assertNotIn('docs/specs/trim', args[-1])
        self.assertEqual(args[args.index('--sandbox') + 1], 'read-only')

    def test_dsk_3_review_rejects_inconsistent_evidence(self):
        for mode, verdict, negative, label in (('readiness', 'READY', 'NOT_READY', 'P'),
                                               ('review', 'APPROVE', 'REQUEST_CHANGES', 'R')):
            good = self.report(mode, verdict)
            blocker = f'- [ ] {label}1 (blocker): spec.md:1 — missing requirement'
            bad = good.replace('No findings.', blocker).replace('pass', 'fail', 1)
            self.env['REPORT'] = bad.replace(verdict, negative)
            self.invoke(REVIEW, 'demo', '--mode', mode)
            for report in (bad, good.replace('No findings.', blocker), good.replace('pass', 'fail'),
                           good.replace(' — spec.md:1', ''), good.replace('pass', 'n.a.'),
                           good + '\nmore', f'Verdict: {negative}\n' + good, f'Verdict: {verdict}'):
                with self.subTest(mode=mode, report=report):
                    self.env['REPORT'] = report
                    self.invoke(REVIEW, 'demo', '--mode', mode, expected=2)

    def test_dsk_3_review_requires_citations_fixes_and_a_consistent_verdict(self):
        for mode in ('readiness', 'review', 'fix'):
            args = ('trim', '--mode', mode, '--bug', 'Preserve whitespace') if mode == 'fix' else ('demo', '--mode', mode)
            positive, negative, label = (('READY', 'NOT_READY', 'P') if mode == 'readiness'
                                         else ('APPROVE', 'REQUEST_CHANGES', 'R'))
            report = self.report(mode, positive)
            prefix = f'- [ ] {label}1 (warning): '
            warning = report.replace('No findings.', prefix + 'spec.md:1 — clarify intent')
            self.env['REPORT'] = warning
            self.invoke(REVIEW, *args)
            for bad in (report.replace('spec.md:1', '...'), report.replace('spec.md:1', 'looks good'),
                        warning.replace('spec.md:1 — clarify intent', '...'),
                        warning.replace('clarify intent', '...'), warning.replace(positive, negative)):
                with self.subTest(mode=mode, report=bad):
                    self.env['REPORT'] = bad
                    self.invoke(REVIEW, *args, expected=2)

    def test_dsk_3_review_citations_accept_project_paths_and_require_positive_lines(self):
        for mode in ('review', 'fix'):
            args = ('trim', '--mode', mode, '--bug', 'Preserve whitespace') if mode == 'fix' else ('demo',)
            for location, status in (('src/routes/[id]/page.tsx:6', 0), ('src/Payment Detail.swift:6', 0),
                                     ('src/Foo[2]:1', 0), (':6', 2), ('foo:0', 2), ('foo:-1', 2), ('foo:', 2)):
                with self.subTest(mode=mode, location=location, section='findings'):
                    self.env['REPORT'] = self.report(mode, 'APPROVE').replace(
                        'No findings.', f'- [ ] R1 (warning): {location} — trim spaces')
                    self.invoke(REVIEW, *args, expected=status)
                with self.subTest(mode=mode, location=location, section='checklist'):
                    self.env['REPORT'] = self.report(mode, 'APPROVE').replace('spec.md:1', location)
                    self.invoke(REVIEW, *args, expected=status)

    def test_dsk_3_review_checklist_requires_a_path_inside_markdown(self):
        for mode in ('readiness', 'review', 'fix'):
            args = ('trim', '--mode', mode, '--bug', 'Preserve whitespace') if mode == 'fix' else ('demo', '--mode', mode)
            report = self.report(mode, 'READY' if mode == 'readiness' else 'APPROVE')
            for citation, status in (('`spec.md:6`', 0), ('`:6`', 2), ('**:6**', 2), ('`...:6`', 2)):
                with self.subTest(mode=mode, citation=citation):
                    self.env['REPORT'] = report.replace('spec.md:1', citation, 1)
                    self.invoke(REVIEW, *args, expected=status)

    def test_dsk_4_default_review_rejects_an_echoed_deepseek_key(self):
        self.env['REPORT'] = self.report('review', 'APPROVE').replace('spec.md:1', 'spec.md:1 ' + KEY)
        self.invoke(REVIEW, 'demo', expected=2)

    def test_dsk_4_unusable_executable_fails_without_a_traceback(self):
        (self.root / 'codex').chmod(0o644)
        self.assertIsNone(self.invoke(REVIEW, 'demo', expected=2))
        self.assertNotIn('Traceback', self.result.stderr)
        self.assertIn('cannot start', self.result.stderr)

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
        self.env['REPORT'] = self.report('review', 'APPROVE').replace('spec.md:1', 'spec.md:1 ' + KEY)
        self.invoke(REVIEW, 'demo', expected=2)
        self.env['REPORT'] = self.report('review', 'APPROVE')
        self.env['FAIL'] = '1'
        self.assertIsNotNone(self.invoke(REVIEW, 'demo', expected=2))
        self.assertEqual(self.result.stdout, '')
        self.assertIn('exit 17', self.result.stderr)
        del self.env['DEEPSEEK_API_KEY']
        self.assertIsNone(self.invoke(REVIEW, 'demo', expected=2))
