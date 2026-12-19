#!/usr/bin/env python3
"""Optional Qoder CLI install and discovery test. No model request or login."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
NAME = 'aegisops-harness'


class QoderCLI(unittest.TestCase):
    def test_native_marketplace(self):
        cli = shutil.which('qodercli') or shutil.which('qoder')
        self.assertIsNotNone(cli, 'Install Qoder CLI first')
        with tempfile.TemporaryDirectory(prefix='aegisops qoder ') as tmp:
            home = Path(tmp)
            project = home / 'example'
            env = {'HOME': tmp, 'PATH': os.environ['PATH'], 'XDG_CONFIG_HOME': str(home / '.config')}
            subprocess.run(['git', 'init', '-q', project], env=env, check=True)

            def run(*args):
                result = subprocess.run(args, env=env, cwd=project, text=True, capture_output=True,
                                        input='', timeout=120)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result.stdout

            catalog = home / 'Qoder marketplace'
            run(sys.executable, ROOT / 'tools/package-qoder.py', catalog)
            plugin_root = catalog / 'plugins' / NAME
            run(cli, 'plugins', 'validate', plugin_root)
            run(cli, 'plugins', 'marketplace', 'add', catalog)
            run(cli, 'plugins', 'install', f'{NAME}@{NAME}')
            plugin, = [p for p in json.loads(run(cli, 'plugins', 'list', '--json')) if p['name'] == NAME]
            self.assertTrue(plugin['enabled'])
            installed = Path(plugin['installPath'])
            self.assertIn(home.resolve(), installed.resolve().parents)
            print('OK local marketplace and isolated plugin installation', flush=True)

            skills = run(cli, 'skills', 'list')
            for path in sorted((plugin_root / 'skills').glob('*/SKILL.md')):
                self.assertIn(f'{NAME}:{path.parent.name} ', skills)
                self.assertEqual(path.read_bytes(), (installed / path.relative_to(plugin_root)).read_bytes())
            self.assertIn(f'{NAME}:code-reviewer', run(cli, 'agents', 'list'))
            print('OK namespaced skills and reviewer', flush=True)

            for file in ('hooks/hooks.json', 'hooks/approval.py', 'hooks/session-start.py',
                         'references/verify-config.md', 'scripts/aidlc.py'):
                self.assertEqual((plugin_root / file).read_bytes(), (installed / file).read_bytes())
            (project / 'AGENTS.md').write_bytes(b'# Team\r\n')
            engine = installed / 'scripts/aidlc.py'
            run('python3', engine, 'rules', 'init')
            run('python3', engine, 'status')
            self.assertTrue((project / '.qoder/rules/aegisops-authority.md').is_file())
            self.assertEqual((project / 'AGENTS.md').read_bytes(), b'# Team\r\n')
            print('OK installed engine, project rules and existing AGENTS.md', flush=True)

            spec = project / 'docs/specs/orders/spec.md'
            spec.parent.mkdir(parents=True)
            spec.write_text('# Orders\n')
            owned = [project / 'AGENTS.md', spec, *(project / '.qoder/rules').glob('*.md')]
            before = {path: path.read_bytes() for path in owned}
            run(cli, 'plugins', 'uninstall', f'{NAME}@{NAME}')
            run(cli, 'plugins', 'marketplace', 'remove', NAME)
            self.assertEqual({path: path.read_bytes() for path in owned}, before)
            print('OK uninstall preserved project memory, specs and rules', flush=True)


if __name__ == '__main__':
    unittest.main()
