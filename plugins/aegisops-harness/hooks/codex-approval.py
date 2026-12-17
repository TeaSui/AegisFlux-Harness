#!/usr/bin/env python3
"""Event: UserPromptSubmit and delegated PreToolUse checks for Codex Bash.

Inputs: Read prompt or command, session_id and PLUGIN_DATA. Store an explicit $approve intent per session.

Decision: Exit 0 for unrelated events or a matching single-use approval. Consume the intent before comparing
    slug, plan flag and five-minute expiry.

Failure: Exit 2 for malformed input, unavailable intent storage or missing, stale or mismatched authorization.

Limits: Intent files are local session data. They cannot establish the identity of a reviewer.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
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


def record(event, data_dir):
    intent = explicit_intent(event.get('prompt'))
    if not intent:
        return 0, ''
    session = event.get('session_id')
    if not isinstance(session, str) or not session or not data_dir:
        return 2, 'approve-guard: cannot safely record Codex approval intent; no session or plugin data path'
    path = store_path(data_dir, session)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps({**intent, 'session_id': session, 'issued_at': time.time()}), encoding='utf-8')
    os.replace(temp, path)
    return 0, ''


def approval_calls(command):
    spec = importlib.util.spec_from_file_location('aegisops_integrate_gate', HERE / 'integrate-gate.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.approve_calls(command)


def normalized_call(arguments):
    slug, plan, skip = '', False, False
    for word in arguments:
        if skip:
            skip = False
        elif word == '--plan':
            plan = True
        elif word == '--delegated':
            return None
        elif word in ('--by', '--repo'):
            skip = True
        elif word.startswith('-'):
            return None
        elif not slug:
            slug = word
        else:
            return None
    return {'slug': slug, 'plan': plan} if slug and not skip else None


def consume(event, data_dir):
    calls = approval_calls(str((event.get('tool_input') or {}).get('command', '')))
    if not calls:
        return 0, ''
    if len(calls) != 1:
        return 2, 'approve-guard: one explicit user invocation can approve one spec or plan at a time'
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
    call = normalized_call(calls[0])
    age = time.time() - float(intent.get('issued_at', 0))
    if intent.get('session_id') != session or age < 0 or age > APPROVAL_TTL_SECONDS:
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
        elif event_name == 'PreToolUse' and event.get('tool_name') == 'Bash':
            code, message = consume(event, data_dir)
        else:
            return 0
    except (json.JSONDecodeError, OSError, TypeError, ValueError, ImportError) as error:
        code, message = 2, f'approve-guard: {type(error).__name__}; refusing approval'
    if message:
        print(message, file=sys.stderr)
    return code


if __name__ == '__main__':
    sys.exit(main())
