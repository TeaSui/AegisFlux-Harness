#!/usr/bin/env python3
"""Event: PreToolUse for Codex Bash and apply_patch.

Inputs: Read tool_name, tool_input, working directory and session metadata from stdin.

Decision: Translate shell commands and patch targets for the shared checks. Exit 0 on success. Forward
    approval verification only after the intent check succeeds.

Failure: Exit 2 for denied operations, malformed events, patches without recognized paths, subprocess errors
    or reported integration skips.

Limits: Only trusted hooks and recognized tool events reach these checks. Keep CI and branch protection
    enabled.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
SPEC_GUARD = ROOT / 'hooks' / 'spec-guard.py'
SECURITY_GATE = ROOT / 'hooks' / 'security-gate.py'
INTEGRATE_GATE = ROOT / 'hooks' / 'integrate-gate.py'
APPROVAL_GATE = ROOT / 'hooks' / 'codex-approval.py'
PATCH_PATH = re.compile(r'^\*\*\* (?:Update|Add|Delete) File: (.+?)\s*$', re.M)
APPROVE_CALL = re.compile(r'(?<![\w./-])(?:[\w./-]+/)?aidlc\.py["\']?\s+approve\b')


def deny(reason):
    sys.stderr.write(f'aegisops-codex-hook: {reason}\n')
    return 2


def invoke(script, payload, cwd, approval_verified=False):
    try:
        env = dict(os.environ, AEGISOPS_HARNESS_STRICT='1')
        if approval_verified:
            env['AEGISOPS_CODEX_APPROVAL_VERIFIED'] = '1'
        result = subprocess.run([sys.executable, str(script)], input=json.dumps(payload), text=True,
                                capture_output=True, cwd=cwd, timeout=180, env=env)
    except (OSError, subprocess.SubprocessError) as error:
        return 2, f'{type(error).__name__}: {error}'
    output = (result.stdout + '\n' + result.stderr).strip()
    if result.returncode == 0 and 'integrate-gate: skipped (' in output:
        return 2, output
    return result.returncode, result.stderr


def translated(payload, tool, tool_input):
    return {'hook_event_name': payload.get('hook_event_name'),
            'session_id': payload.get('session_id'), 'transcript_path': payload.get('transcript_path'),
            'cwd': payload.get('cwd'),
            'tool_name': tool, 'tool_input': tool_input}


def main():
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict) or not isinstance(payload.get('tool_input'), dict):
            return deny('invalid Codex hook event; refusing the tool call')
        tool = payload.get('tool_name')
        cwd = payload.get('cwd')
        if not isinstance(cwd, str) or not cwd:
            return deny('missing Codex working directory; refusing the tool call')
        if tool == 'Bash':
            event = translated(payload, 'Bash', {'command': payload['tool_input'].get('command', '')})
            code, message = invoke(APPROVAL_GATE, event, cwd)
            if code:
                return deny(message.strip() or 'explicit Codex approval intent was rejected')
            # The approval adapter accepts only a one-use intent created from the user's explicit $approve prompt.
            approval_verified = bool(APPROVE_CALL.search(event['tool_input']['command']))
            for script in (SECURITY_GATE, INTEGRATE_GATE):
                code, message = invoke(script, event, cwd, approval_verified=approval_verified)
                if code:
                    return deny(message.strip() or f'{script.name} denied the command')
            return 0
        if tool == 'apply_patch':
            patch = payload['tool_input'].get('command')
            if not isinstance(patch, str) or not patch.startswith('*** Begin Patch'):
                return deny('unrecognized apply_patch payload; refusing to edit')
            paths = PATCH_PATH.findall(patch)
            if not paths:
                return deny('apply_patch contains no parseable file paths; refusing to edit')
            for path in paths:
                event = translated(payload, 'Write', {'file_path': path})
                code, message = invoke(SPEC_GUARD, event, cwd)
                if code:
                    return deny(message.strip() or f'spec guard denied {path}')
            return 0
        return 0
    except (json.JSONDecodeError, OSError, TypeError, ValueError) as error:
        return deny(f'{type(error).__name__}; refusing the tool call')


if __name__ == '__main__':
    sys.exit(main())
