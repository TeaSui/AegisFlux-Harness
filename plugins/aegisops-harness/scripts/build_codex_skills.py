#!/usr/bin/env python3
"""Build the Codex skill adapter from the canonical Claude skill sources.

The canonical files own the workflow. Translate host tools, paths, review commands
and the explicit approval flow required by the Codex hooks.
"""
from pathlib import Path
import re
import sys

from adapters.codex import render


PLUGIN = Path(__file__).resolve().parents[1]
SOURCE = PLUGIN / 'skills'
DEST = PLUGIN / 'codex' / 'skills'


def main():
    errors = []
    names = {p.parent.name for p in SOURCE.glob('*/SKILL.md') if p.parent.name != 'synced'}
    if not names:
        errors.append('missing canonical skills')
    for stale in sorted(DEST.glob('*/SKILL.md')):
        if stale.parent.name not in names:
            errors.append(f'{stale.relative_to(PLUGIN)} has no canonical skill')
    for name in sorted(names):
        source = SOURCE / name / 'SKILL.md'
        target = DEST / name / 'SKILL.md'
        canonical = source.read_text(encoding='utf-8')
        try:
            outputs = {target: render(name, canonical)}
        except ValueError as error:
            errors.append(f'{name}: {error}')
            continue
        policy = target.parent / 'agents' / 'openai.yaml'
        metadata = canonical.split('\n---\n', 1)[0]
        if name == 'approve' or re.search(r'^disable-model-invocation:\s*true\s*$', metadata, re.M):
            outputs[policy] = 'policy:\n  allow_implicit_invocation: false\n'
        elif policy.is_file() and 'allow_implicit_invocation: false' in policy.read_text(encoding='utf-8'):
            errors.append(f'{policy.relative_to(PLUGIN)}: remove the stale explicit invocation policy')
        for path, expected in outputs.items():
            if '--check' in sys.argv:
                if not path.is_file() or path.read_text(encoding='utf-8') != expected:
                    errors.append(f'{path.relative_to(PLUGIN)} is stale; run scripts/build_codex_skills.py')
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(expected, encoding='utf-8')
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        return 1
    print(f'OK {len(names)} Codex skills ' + ('match canonical sources' if '--check' in sys.argv else 'generated'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
