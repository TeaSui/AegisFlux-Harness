#!/usr/bin/env python3
"""Deterministic cross-runtime lifecycle contract eval; no model/runtime claims."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
PLUGIN = REPO / 'plugins' / 'aegisops-harness'


def run(args, cwd, expected=0):
    # Packaging reads HEAD in the checkout, which may belong to the CI runner outside its container.
    env = dict(HOME=str(cwd), PATH=os.environ['PATH'], GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='safe.directory', GIT_CONFIG_VALUE_0=str(REPO))
    result = subprocess.run(args, cwd=cwd, env=env, text=True, capture_output=True, timeout=30)
    if result.returncode != expected:
        raise AssertionError(f'{args}: expected exit {expected}, got {result.returncode}\n'
                             f'stdout={result.stdout}\nstderr={result.stderr}')
    return result


def evaluate(runtime, root):
    work = root / runtime
    work.mkdir()
    run(['git', 'init', '-q', str(work)], root)
    engine = PLUGIN / 'scripts/aidlc.py'
    if runtime != 'claude':
        catalog = root / (runtime + '-marketplace')
        run([sys.executable, REPO / f'tools/package-{runtime}.py', catalog], root)
        engine = catalog / 'plugins/aegisops-harness/scripts/aidlc.py'
    if runtime in ('codex', 'qoder'):
        (work / 'AGENTS.md').write_text('# Existing instructions\nKeep formatting.\n')
    options = ['--runtime', 'codex'] if runtime == 'codex' else []
    run([sys.executable, str(engine), 'rules', 'init', *options, '--repo', str(work)], root)
    run([sys.executable, str(engine), 'init', 'refunds', '--key', 'RFD', '--repo', str(work)], root)

    # All adapters share the same engine state and human approval gate.
    status = run([sys.executable, str(engine), 'status', '--json', '--repo', str(work)], root)
    payload = json.loads(status.stdout)
    assert payload['specs'][0]['stage'] == 'proposed', (runtime, payload)
    denied = run([sys.executable, str(engine), 'advance', 'refunds', 'specified', '--repo', str(work)], root, 1)
    assert 'approved' in (denied.stdout + denied.stderr).lower(), (runtime, denied.stdout, denied.stderr)

    if runtime == 'codex':
        agents = (work / 'AGENTS.md').read_text()
        assert agents.startswith('# Existing instructions\nKeep formatting.\n')
        assert 'BEGIN AegisOps-Harness managed Codex rules' in agents
    else:
        assert (work / f'.{runtime}' / 'rules' / 'aegisops-authority.md').is_file()
        if runtime == 'qoder':
            assert (work / 'AGENTS.md').read_text() == '# Existing instructions\nKeep formatting.\n'
            assert not (work / '.claude').exists()
    return {'runtime': runtime, 'stage': payload['specs'][0]['stage'], 'approval_gate': 'blocked_without_human_approval'}


def main():
    with tempfile.TemporaryDirectory(prefix='aegisops-runtime-eval-') as temp:
        root = Path(temp)
        results = [evaluate(runtime, root) for runtime in ('claude', 'codex', 'qoder')]
    assert {result['stage'] for result in results} == {'proposed'}
    assert {result['approval_gate'] for result in results} == {'blocked_without_human_approval'}
    print(json.dumps({'result': 'PASS', 'eval': 'shared lifecycle and approval contract',
                      'runtimes': results,
                      'scope': 'adapter plus shared-engine integration; not a model or desktop runtime E2E'}, indent=2))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (AssertionError, OSError, subprocess.SubprocessError, ValueError, KeyError) as error:
        print(f'FAIL cross-runtime lifecycle contract: {error}', file=sys.stderr)
        sys.exit(1)
