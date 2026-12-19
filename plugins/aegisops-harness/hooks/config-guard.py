#!/usr/bin/env python3
"""Event: PreToolUse for Edit, Write and MultiEdit.
Inputs: Read tool_input.file_path and check whether the target exists.
Decision: Exit 2 before changing an existing .aidlc.json. Initial creation is allowed.
Failure: Unreadable events fail open. AEGISOPS_HARNESS_CONFIG_GUARD=off disables this guard.
Limits: Shell redirects are invisible. CI reads the pinned configuration from the base branch.
"""
import json
import os
import pathlib
import sys


def main():
    if os.environ.get('AEGISOPS_HARNESS_CONFIG_GUARD', '').lower() == 'off':
        return 0
    payload = json.load(sys.stdin)
    if payload.get('tool_name') not in ('Edit', 'Write', 'MultiEdit'):
        return 0
    path = str((payload.get('tool_input') or {}).get('file_path', ''))
    target = pathlib.Path(path.replace('\\', '/'))
    if not target.exists() or '.aidlc.json' not in (target.name, target.resolve().name):
        return 0
    sys.stderr.write(
        f'config-guard: {path} already exists and pins the command that verifies this work: an agent does not edit it. '
        'Tell the user what it misses (a test task it does not run, a tool it waives); a person changes it in its own '
        'commit. Off with AEGISOPS_HARNESS_CONFIG_GUARD=off.\n')
    return 2


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:  # a guard rail must never block on its own failure
        sys.exit(0)
