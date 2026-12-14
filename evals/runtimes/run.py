#!/usr/bin/env python3
"""Deterministic cross-runtime lifecycle contract eval; no model/runtime claims."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
PLUGIN = REPO / 'plugins' / 'aegisops-harness'
ENGINE = PLUGIN / 'scripts' / 'aidlc.py'


def run(args, cwd, expected=0):
    result = subprocess.run(args, cwd=cwd, text=True, capture_output=True, timeout=30)
    if result.returncode != expected:
        raise AssertionError(f'{args}: expected exit {expected}, got {result.returncode}\n'
                             f'stdout={result.stdout}\nstderr={result.stderr}')
    return result


def evaluate(runtime, root):
    work = root / runtime
    work.mkdir()
    run(['git', 'init', '-q', str(work)], root)
    if runtime == 'codex':
        (work / 'AGENTS.md').write_text('# Existing instructions\nKeep formatting.\n')
    run([sys.executable, str(ENGINE), 'rules', 'init', '--runtime', runtime, '--repo', str(work)], root)
    run([sys.executable, str(ENGINE), 'init', 'refunds', '--key', 'RFD', '--repo', str(work)], root)

    # Both adapters share the same engine state and human approval gate.
    status = run([sys.executable, str(ENGINE), 'status', '--json', '--repo', str(work)], root)
    payload = json.loads(status.stdout)
    assert payload['specs'][0]['stage'] == 'proposed', (runtime, payload)
    denied = run([sys.executable, str(ENGINE), 'advance', 'refunds', 'specified', '--repo', str(work)], root, 1)
    assert 'approved' in (denied.stdout + denied.stderr).lower(), (runtime, denied.stdout, denied.stderr)

    if runtime == 'codex':
        agents = (work / 'AGENTS.md').read_text()
        assert agents.startswith('# Existing instructions\nKeep formatting.\n')
        assert 'BEGIN AegisOps-Harness managed Codex rules' in agents
    else:
        assert (work / '.claude' / 'rules' / 'aegisops-authority.md').is_file()
    return {'runtime': runtime, 'stage': payload['specs'][0]['stage'], 'approval_gate': 'blocked_without_human_approval'}


def main():
    with tempfile.TemporaryDirectory(prefix='aegisops-runtime-eval-') as temp:
        root = Path(temp)
        results = [evaluate(runtime, root) for runtime in ('claude', 'codex')]
    assert results[0]['stage'] == results[1]['stage']
    assert results[0]['approval_gate'] == results[1]['approval_gate']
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
