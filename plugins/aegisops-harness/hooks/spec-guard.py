#!/usr/bin/env python3
"""PreToolUse hook (Edit|Write|MultiEdit): spec.md and plan.md are not edited in place once approved.

`spec.md` is editable while the spec is `proposed` (or `integrated`, see below); `plan.md` while it is `proposed`,
`specified` or `integrated`. Later, a change goes through the gate: ask the user, then `aidlc advance <spec> proposed|specified
--back --reason "..."`, edit, approve again (rules/spec-integrity.md). Two things pass at any stage: ticking an acceptance
box (`- [ ]` to `- [x]`, verify step 6), and the Learn amendment at `integrated`, which `aidlc approve` records
again (skills/learn). An unknown status fails open (the engine reports it). A guard rail for the default path: it reads the README the session can also write, and it does not
see a shell redirect. Off with AEGISOPS_HARNESS_SPEC_GUARD=off. Fails open on anything it cannot read.
"""
import json
import os
import pathlib
import re
import sys

TARGET = re.compile(r'(?:^|/)docs/specs/([^/]+)/(spec|plan)\.md$')
STAGES = ('proposed', 'specified', 'planned', 'executing', 'verified', 'integrated', 'learned')
EDITABLE = {'spec': ('proposed', 'integrated'), 'plan': ('proposed', 'specified', 'integrated')}
BOX = re.compile(r'^(\s*[-*+]\s+\[)[ xX](\])', re.M)
BACK = {'spec': 'proposed', 'plan': 'specified'}


def status(readme):
    try:
        text = readme.read_text(encoding='utf-8')
    except OSError:
        return None
    block = re.match(r'\A---\n(.*?)\n---', text, re.S)
    found = re.search(r'(?m)^status:\s*(\S+)', block.group(1)) if block else None
    return found.group(1).strip('\'"').lower() if found else 'proposed'


def box_toggle_only(tool, tin, path):
    """True when the edit changes nothing but acceptance-box characters."""
    flat = lambda text: BOX.sub(r'\1?\2', text)
    if tool == 'Write':
        try:
            old = pathlib.Path(path).read_text(encoding='utf-8')
        except OSError:
            return False
        new = str(tin.get('content', ''))
        return old != new and flat(old) == flat(new)
    edits = tin.get('edits') if tool == 'MultiEdit' else [tin]
    edits = [e for e in edits or [] if isinstance(e, dict)]
    pairs = [(str(e.get('old_string') or ''), str(e.get('new_string') or '')) for e in edits]
    return bool(pairs) and all(old and old != new and flat(old) == flat(new) for old, new in pairs)


def main():
    if os.environ.get('AEGISOPS_HARNESS_SPEC_GUARD', '').lower() == 'off':
        return 0
    payload = json.load(sys.stdin)
    if payload.get('tool_name') not in ('Edit', 'Write', 'MultiEdit'):
        return 0
    path = str((payload.get('tool_input') or {}).get('file_path', '')).replace('\\', '/')
    match = TARGET.search(path)
    if not match:
        return 0
    slug, kind = match.groups()
    current = status(pathlib.Path(path).parent / 'README.md')
    if current is None or current not in STAGES or current in EDITABLE[kind]:
        if os.environ.get('AEGISOPS_HARNESS_STRICT') == '1' and (current is None or current not in STAGES):
            sys.stderr.write(f'spec-guard: cannot establish valid status for {slug}; refusing to edit.\n')
            return 2
        return 0
    if kind == 'spec' and box_toggle_only(payload.get('tool_name'), payload.get('tool_input') or {}, path):
        return 0
    sys.stderr.write(
        f'spec-guard: {kind}.md of {slug} is approved ({current}); an approval covers the text it approved. To change it, '
        f'ask the user, then run python3 "${{CLAUDE_PLUGIN_ROOT}}/scripts/aidlc.py" advance {slug} {BACK[kind]} --back --reason "<why>", edit, '
        f'approve again (rules/spec-integrity.md). Off with AEGISOPS_HARNESS_SPEC_GUARD=off.\n')
    return 2


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:  # a guard rail must never block on its own failure
        sys.exit(2 if os.environ.get('AEGISOPS_HARNESS_STRICT') == '1' else 0)
