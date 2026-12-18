#!/usr/bin/env python3
"""Event: Qoder SessionStart on launch, resume or context refresh.
Inputs: The installed location of this script.
Decision: Supply the plugin's absolute paths to skills and subagents.
Failure: A missing engine stops the lookup with a diagnostic.
Limits: This provides context only. Project rules load independently from .qoder/rules/.
"""
from pathlib import Path
import shlex
import sys


def main():
    root = Path(__file__).resolve().parents[1]
    if not (root / 'scripts/aidlc.py').is_file() or not str(root).isprintable():
        print('AegisOps: check the plugin installation path.', file=sys.stderr)
        return 1
    # Hook environment variables need not be available in the agent's own Bash tool.
    print('In AegisOps skills and reviews, resolve ${QODER_PLUGIN_ROOT} to', shlex.quote(str(root)) + '.',
          'Use the absolute path in shell commands. For example, run',
          'python3', shlex.quote(str(root / 'scripts/aidlc.py')), 'status')
    return 0


if __name__ == '__main__':
    sys.exit(main())
