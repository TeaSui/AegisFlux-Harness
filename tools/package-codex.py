#!/usr/bin/env python3
"""Stage a fresh Codex-only marketplace from committed files, without changing trust."""
import argparse
import io
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = 'plugins/aegisops-harness'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    target = parser.parse_args().destination.absolute()
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    data = subprocess.check_output(['git', 'archive', '--format=zip', revision,
                                    '.agents/plugins/marketplace.json', PLUGIN], cwd=ROOT)
    if target.exists():
        parser.error('choose a new directory')
    target.mkdir(mode=0o700, parents=True)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        # Portable manifests select skills/ ahead of the adapter's codex/skills/.
        for item in archive.infolist():
            if item.filename != PLUGIN + '/plugin.json':
                archive.extract(item, target)
    subprocess.run([sys.executable, str(target / PLUGIN / 'scripts/build_codex_skills.py'), '--check'],
                   cwd=target, check=True)
    print('Packaged Codex adapter from ' + revision)


if __name__ == '__main__':
    main()
