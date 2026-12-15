#!/usr/bin/env python3
"""One-use explicit user approval intent for Codex's shared AIDLC approve guard."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
USER_APPROVAL = re.compile(r'^\s*\$approve\s+([a-z0-9]+(?:-[a-z0-9]+)*)(?:\s+(--plan))?\s*$')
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
    if not intent:
        return 0, ''
    session = event.get('session_id')
    if not isinstance(session, str) or not session or not data_dir:
        return 2, 'approve-guard: cannot safely record Codex approval intent; no session or plugin data path'
    key = binding(event)
    if not key:
        return 2, 'approve-guard: cannot determine worktree and Git approver'
    path = store_path(data_dir, session)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps({**intent, 'binding': key, 'issued_at': time.time()}), encoding='utf-8')
    os.replace(temp, path)
    return 0, ''


def normalized_call(command, calls):
    """Accept only the generated standalone invocation or its resolved local script path."""
    if len(calls) != 1 or len(calls[0]) not in (1, 2):
        return None
    slug, *options = calls[0]
    if options not in ([], ['--plan']) or not re.fullmatch('[a-z0-9]+(?:-[a-z0-9]+)*', slug):
        return None
    roots = {str(HERE.parent), '${AEGISOPS_HARNESS_PLUGIN_ROOT}', '$AEGISOPS_HARNESS_PLUGIN_ROOT'}
    configured = os.environ.get('AEGISOPS_HARNESS_PLUGIN_ROOT')
    if configured and Path(configured).is_absolute():
        roots.add(configured)
    paths = set()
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
    if not isinstance(session, str) or not session or not data_dir:
        return 2, 'approve-guard: Codex approval requires an explicit $approve prompt in this session'
    path = store_path(data_dir, session)
    try:
        intent = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return 2, 'approve-guard: type $approve <slug> [--plan] yourself before recording approval'
    # Consume before validation so a mismatched command cannot replay the intent against another target.
    try:
        path.unlink()
    except OSError:
        return 2, 'approve-guard: approval intent could not be consumed; refusing to record approval'
    call = normalized_call(event['tool_input']['command'], calls)
    age = time.time() - float(intent.get('issued_at', 0))
    key = binding(event)
    if not key or intent.get('binding') != key or age < 0 or age > APPROVAL_TTL_SECONDS:
        return 2, 'approve-guard: approval intent is for another session or has expired'
    if not call or (call['slug'], call['plan']) != (intent.get('slug'), intent.get('plan')):
        return 2, 'approve-guard: approval intent does not match the requested spec or plan'
    return 0, ''


def main():
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            raise ValueError('event must be an object')
        event_name = event.get('hook_event_name')
        data_dir = os.environ.get('PLUGIN_DATA')
        if event_name == 'UserPromptSubmit':
            code, message = record(event, data_dir)
        else:
            return 2
    except (json.JSONDecodeError, OSError, TypeError, ValueError, ImportError) as error:
        code, message = 2, f'approve-guard: {type(error).__name__}; refusing approval'
    if message:
        print(message, file=sys.stderr)
    return code


if __name__ == '__main__':
    sys.exit(main())
