#!/usr/bin/env python3
"""Event: Qoder UserPromptSubmit and the PreToolUse approval check in integrate-gate.py.
Inputs: A standalone user command, session, working directory and the plugin data directory.
Decision: Replace the session intent on each prompt. Claim once before checking the exact command.
Failure: Reject approvals with missing, expired, unreadable or mismatched state.
Limits: Local process state is not independent proof of identity. Require protected-branch review.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
USER_APPROVAL = re.compile(r'^[ \t]*/aegisops-harness:approve[ \t]+([a-z0-9]+(?:-[a-z0-9]+)*)(?:[ \t]+(--plan))?[ \t]*$')
APPROVAL_TTL_SECONDS = 300


def store_path(data_dir, session_id):
    key = hashlib.sha256(session_id.encode('utf-8')).hexdigest()
    return Path(data_dir) / 'approval-intents' / f'{key}.json'


def explicit_intent(prompt):
    if not isinstance(prompt, str):
        return None
    match = USER_APPROVAL.fullmatch(prompt)
    return {'slug': match.group(1), 'plan': bool(match.group(2))} if match else None


def binding(event):
    cwd = event.get('cwd')
    if not isinstance(cwd, str) or not Path(cwd).is_absolute():
        return None

    def git(path, *args):
        return subprocess.check_output(['git', *args], cwd=path, text=True,
                                       stderr=subprocess.DEVNULL, timeout=1).strip()
    try:
        root = git(cwd, 'rev-parse', '--show-toplevel')
        if not root:
            return None
        root = str(Path(root).resolve(strict=True))
        user = git(root, 'config', 'user.name')
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if not user or not event.get('session_id'):
        return None
    identity = json.dumps([root, user, event['session_id']])
    return hashlib.sha256(identity.encode()).hexdigest()


def record(event, data_dir):
    intent = explicit_intent(event.get('prompt'))
    session = event.get('session_id')
    if not isinstance(session, str) or not session.strip() or not data_dir:
        if not intent:
            return 0, ''
        return 2, 'approve-guard: cannot safely record Qoder approval intent'
    path = store_path(data_dir, session)
    path.unlink(missing_ok=True)
    if not intent:
        return 0, ''
    key = binding(event)
    if not key:
        return 2, 'approve-guard: cannot determine worktree and Git approver'
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        temp = Path(folder) / 'intent'
        with temp.open('x', encoding='utf-8') as stream:
            if hasattr(os, 'fchmod'):
                os.fchmod(stream.fileno(), 0o600)
            json.dump({**intent, 'binding': key, 'issued_at': time.time()}, stream)
        os.replace(temp, path)
    return 0, ''


def normalized_call(command, calls):
    """Accept only the generated standalone invocation or its resolved local script path."""
    if len(calls) != 1 or len(calls[0]) not in (1, 2):
        return None
    slug, *options = calls[0]
    if options not in ([], ['--plan']) or not re.fullmatch('[a-z0-9]+(?:-[a-z0-9]+)*', slug):
        return None
    roots = {str(HERE.parent), '${QODER_PLUGIN_ROOT}', '$QODER_PLUGIN_ROOT'}
    paths = {shlex.quote(str(HERE.parent / 'scripts/aidlc.py'))}
    for root in roots:
        if root.startswith('$') or not re.search(r'["`$\\\r\n]', root):
            paths.add(f'"{root}/scripts/aidlc.py"')
        if re.fullmatch(r'[a-zA-Z0-9_./-]+', root):
            paths.add(f'{root}/scripts/aidlc.py')
    suffix = ' approve ' + ' '.join(calls[0])
    if command.strip() not in {'python3 ' + path + suffix for path in paths}:
        return None
    return {'slug': slug, 'plan': bool(options)}


def consume(event, data_dir, calls):
    session = event.get('session_id')
    if not isinstance(session, str) or not session.strip() or not data_dir:
        return 2, 'approve-guard: Qoder approval requires an explicit /aegisops-harness:approve prompt in this session'
    path = store_path(data_dir, session)
    try:
        # Claim before reading. A later prompt can replace the original path safely.
        with tempfile.TemporaryDirectory(dir=path.parent) as folder:
            claim = Path(folder) / 'intent'
            os.replace(path, claim)
            if claim.is_symlink() or not claim.is_file() or claim.stat().st_size > 4096:
                raise ValueError
            raw = claim.read_text(encoding='utf-8')
            intent = json.loads(raw)
            if (not isinstance(intent, dict)
                    or set(intent) != {'issued_at', 'binding', 'slug', 'plan'}
                    or type(intent['plan']) is not bool or type(intent['issued_at']) is not float):
                raise ValueError
    except (OSError, ValueError, RecursionError):
        return 2, 'approve-guard: type /aegisops-harness:approve <slug> [--plan] yourself before recording approval'
    call = normalized_call(event['tool_input']['command'], calls)
    age = time.time() - intent['issued_at']
    key = binding(event)
    if not key or intent['binding'] != key or not 0 <= age <= APPROVAL_TTL_SECONDS:
        return 2, 'approve-guard: approval binding is invalid or has expired'
    if not call or (call['slug'], call['plan']) != (intent['slug'], intent['plan']):
        return 2, 'approve-guard: approval intent does not match the requested spec or plan'
    return 0, ''


def main():
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            raise ValueError('event must be an object')
        event_name = event.get('hook_event_name')
        data_dir = os.environ.get('QODER_PLUGIN_DATA')
        if event_name == 'UserPromptSubmit':
            code, message = record(event, data_dir)
        else:
            return 2
    except (json.JSONDecodeError, OSError, TypeError, ValueError, ImportError) as error:
        code, message = 2, f'approve-guard: refusing approval ({type(error).__name__})'
    if message:
        print(message, file=sys.stderr)
    return code


if __name__ == '__main__':
    sys.exit(main())
