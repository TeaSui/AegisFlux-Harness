"""Native distribution, privacy and runtime event contracts."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / 'plugins/aegisops-harness'
sys.path.insert(0, str(PLUGIN / 'scripts'))
from aidlc_lib import telemetry


class NativeTests(unittest.TestCase):
    def test_nat_1_distribution(self):
        with tempfile.TemporaryDirectory() as home:
            target = Path(home) / 'catalog'
            cmd = [sys.executable, str(ROOT / 'tools/package-codex.py'), str(target)]
            build = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            marketplace = json.loads((target / '.agents/plugins/marketplace.json').read_text())
            plugin = target / marketplace['plugins'][0]['source']['path']
            self.assertFalse((plugin / 'plugin.json').exists())
            self.assertTrue((PLUGIN / 'plugin.json').exists())
            manifest = json.loads((plugin / '.codex-plugin/plugin.json').read_text())
            self.assertEqual(len(list((plugin / manifest['skills']).glob('*/SKILL.md'))), 12)
            self.assertIn('AEGISOPS_HARNESS_PLUGIN_ROOT',
                          (plugin / manifest['skills'] / 'aidlc/SKILL.md').read_text())
            self.assertEqual((plugin / manifest['hooks']).read_bytes(), (PLUGIN / 'hooks/codex-hooks.json').read_bytes())
            self.assertTrue((plugin / 'scripts/aidlc_lib/telemetry.py').is_file())
            self.assertFalse(list(plugin.rglob('*.pyc')))
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
