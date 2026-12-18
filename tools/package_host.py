"""Build local marketplaces from one committed revision. No changes to user settings or trust."""
import argparse
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = Path('plugins/aegisops-harness')


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def qoder(source, target):
    plugin = source / PLUGIN
    destination = target / PLUGIN
    sys.path.insert(0, str(plugin / 'scripts'))
    from adapters.qoder import render

    manifest = json.loads((plugin / '.claude-plugin/plugin.json').read_text(encoding='utf-8'))
    manifest.pop('$schema', None)
    manifest.update(displayName='AegisOps Harness', description='Run the backend lifecycle in Qoder CLI with '
                    'explicit approvals, a pinned test suite, review and CI gates.')
    write_json(destination / '.qoder-plugin/plugin.json', manifest)
    write_json(target / '.qoder-plugin/marketplace.json', {
        'name': manifest['name'], 'owner': manifest['author'],
        'plugins': [{'name': manifest['name'], 'description': manifest['description'],
                     'source': './' + PLUGIN.as_posix(), 'category': 'development'}],
        'metadata': {'description': 'AegisOps backend lifecycle for Qoder CLI.'},
    })
    for folder in ('skills', 'agents', 'references', 'rules'):
        for path in (plugin / folder).rglob('*'):
            if not path.is_file():
                continue
            out = destination / path.relative_to(plugin)
            out.parent.mkdir(parents=True, exist_ok=True)
            if path.suffix == '.md':
                out.write_text(render(path, path.read_text(encoding='utf-8')), encoding='utf-8')
            else:
                shutil.copyfile(path, out)
    shutil.copytree(source / 'adapters/qoder/hooks', destination / 'hooks', dirs_exist_ok=True)


def package(host, source, target):
    plugin = source / PLUGIN
    destination = target / PLUGIN
    for folder in ('scripts/aidlc_lib', 'hooks'):
        shutil.copytree(plugin / folder, destination / folder,
                        ignore=shutil.ignore_patterns('*.json', 'codex-*.py', '__pycache__'))
    for file in ('scripts/aidlc.py', 'scripts/pr.py'):
        shutil.copy2(plugin / file, destination / file)
    if host == 'qoder':
        qoder(source, target)
        return
    # A portable plugin.json would select the Claude skills ahead of the Codex adapter.
    subprocess.run([sys.executable, plugin / 'scripts/build_codex_skills.py', '--check'], check=True)
    shutil.copytree(source / '.agents', target / '.agents')
    for folder in ('.codex-plugin', 'codex', 'agents', 'rules', 'references'):
        shutil.copytree(plugin / folder, destination / folder)
    for file in ('hooks/codex-hooks.json', 'hooks/codex-pre-tool-use.py', 'hooks/codex-approval.py',
                 'scripts/codex-review.py', 'scripts/deepseek.py'):
        shutil.copy2(plugin / file, destination / file)


def main(host):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    target = parser.parse_args().destination.absolute()
    if target.exists() or target.is_symlink():
        parser.error('choose a new directory')
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    paths = ['.agents/plugins/marketplace.json' if host == 'codex' else 'adapters/qoder', PLUGIN]
    data = subprocess.check_output(['git', 'archive', '--format=zip', revision, *paths], cwd=ROOT)
    with tempfile.TemporaryDirectory(prefix='aegisops-source-') as tmp:
        source = Path(tmp)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            archive.extractall(source)
        package(host, source, source / 'marketplace')
        target.mkdir(mode=0o700, parents=True)
        shutil.copytree(source / 'marketplace', target, dirs_exist_ok=True)
    print(f'Packaged {host.capitalize()} adapter from {revision}')
