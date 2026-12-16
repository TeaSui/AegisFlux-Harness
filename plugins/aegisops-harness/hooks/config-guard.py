#!/usr/bin/env python3
"""PreToolUse hook (Edit|Write|MultiEdit): an existing `.aidlc.json` is not edited by the agent.

The file pins the command every gate trusts, so the session that is judged by it does not rewrite it. Writing a file that
does not exist yet (`aidlc config init` creates it from the build, with no agent in the loop) is allowed; changing one
that exists is a person's change, made in its own commit. A guard rail for the default path: it does not see a shell
redirect (`sed -i`, `>`), and the gates read the file from the default branch anyway, so a local edit is only a warning
there. Off with AEGISOPS_HARNESS_CONFIG_GUARD=off. Fails open on anything it cannot read.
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
    if pathlib.PurePath(path.replace('\\', '/')).name != '.aidlc.json' or not pathlib.Path(path).exists():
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
