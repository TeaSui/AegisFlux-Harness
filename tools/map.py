#!/usr/bin/env python3
"""Generate HOW-IT-WORKS.md, the one-page human map of the plugin, from the plugin's own sources.

  python3 tools/map.py           write HOW-IT-WORKS.md
  python3 tools/map.py --check   exit 1 when HOW-IT-WORKS.md is stale (tools/check-setup.py runs this)

Sources: skills/*/SKILL.md and agents/*.md frontmatter. COMMANDS and SUPPORT below are the only
hand-kept grouping; check-setup fails when a skill is in neither.
"""
import json
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
ROOT = REPO / 'plugins' / 'aegisops-harness'
OUT = REPO / 'HOW-IT-WORKS.md'  # the repository's page, not part of what ships

# Situation → command → what it loads. The only hand-kept part; check-setup fails when a skill is in no row.
COMMANDS = (
    ('New backend feature or behaviour change (a request or a pasted spec)', 'aidlc',
     ('specify', 'plan', 'execute', 'verify', 'integrate', 'learn')),
    ('Stage 1: spec.md, security, the spec approval', 'specify', ()),
    ('Approve a spec, or with --plan its plan (your words, not the model\'s)', 'approve', ()),
    ('Stage 2: plan.md, tasks.md, the plan approval', 'plan', ()),
    ('Stage 3: execute the tasks test-first', 'execute', ('test-driven-development',)),
    ('Stage 4: the pinned full suite, then one reviewer → verified', 'verify', ()),
    ('Stage 5: PR, CI, integrate.md → integrated (merge on request)', 'integrate', ()),
    ('Stage 6: after the merge, learn.md, the spec amended, the docs promoted → learned', 'learn', ()),
    ('Bug fix or small change with no new decision', 'fix',
     ('test-driven-development', 'verify', 'integrate')),
)
# User-started skills (disable-model-invocation) with the situation they serve (their own descriptions follow in the map).
COMMAND_FILES = {
    'upgrade-service-docs': 'After the merge: promote the spec into the living docs, write its traceability, refresh AGENTS.md',
    'generate-service-docs': 'A service has no living docs or AGENTS.md yet',
}
# Support skills: not started by the user; a stage invokes them with the Skill tool when the change calls for them.
SUPPORT = (
    ('test-driven-development', 'execute, fix: before any production code'),
)

# Hook script → what it does to the session (one line each; the script's docstring has the detail).
GATES = (
    ('spec-guard.py', 'Edit / Write', 'an approved spec.md or plan.md is not edited in place: ask the user, `advance --back`, then approve again (ticking a box and the Learn amendment pass)'),
    ('config-guard.py', 'Edit / Write', 'an existing `.aidlc.json` is not edited by the agent: a person changes it, in its own commit'),
    ('security-gate.py', 'git commit / push (any spelling)', 'blocked while gitleaks finds a secret'),
    ('integrate-gate.py', 'merging a PR (gh, API call or GitHub MCP)', 'blocked until the branch\'s spec passes the '
     '`integrated` gate'),
    ('integrate-gate.py', 'Claude Code approval', 'requires the user’s command, an explicit approval answer or a request that delegated the decisions'),
    ('approval.py', 'Codex and Qoder approvals', 'binds a single attempt to the prompt, session, worktree, Git name and document for five minutes'),
    ('codex-approval.py', 'Codex UserPromptSubmit', 'records a single-use intent for a standalone `$approve` prompt'),
    ('codex-pre-tool-use.py', 'Codex Bash and apply_patch', 'checks approval intent and applies shared command and file policies'),
)

GLOSSARY = (
    ('Command', 'a skill started with `/aegisops-harness:<name>` in Claude Code or Qoder CLI, or `$<name>` in Codex.'),
    ('AIDLC', 'proposed → specified → planned → executing → verified → integrated → learned (the book\'s six phases); '
              '`scripts/aidlc.py advance` moves a stage only when its gate passes.'),
    ('Two approvals', '`approved_by` (the spec) and `plan_approved_by` (the plan), each recorded by `aidlc approve`; '
                      'merge and deploy need the user\'s words.'),
    ('Trust boundary', 'PII or money, auth/session/permissions, a new public endpoint, a new vendor, secrets or '
                       'security config. Unsure counts as yes.'),
    ('Path gate', 'migrations, auth, payments, infra, CI files and destructive SQL: a human reads the diff first.'),
    ('spec.md', 'Goal, Context, Constraints (incl. Security), Acceptance Criteria (testable), Non-Goals.'),
    ('Criterion ID', 'acceptance criterion n of a spec with `key: RFD` is `RFD-n`; a test carries it in its name, and the pinned '
                 'run must show that test passing.'),
    ('Pinned command', 'the full-suite command in `.aidlc.json`, read from the default branch: the session that is '
                       'verified does not choose what verifies it.'),
    ('Stateless proof', 'nothing is stored about a past run; `advance verified` and `aidlc ci` run the suite now.'),
    ('Task', 'one agent session in tasks.md, with Blocked by, Covers and done checks; plan.md holds approach and trade-offs.'),
    ('Learn', 'five answers in learn.md after the merge, the spec amended, the lesson written to a rule; an escaped defect becomes a regression test.'),
)


def frontmatter(path):
    text = path.read_text(errors='replace')
    match = re.match(r'---\s*\n(.*?)\n---', text, re.S)
    fields, current = {}, None
    for line in (match.group(1).splitlines() if match else []):
        if line.startswith((' ', '\t')):
            if current:  # continuation of a YAML block scalar (| or >)
                fields[current] = (fields[current] + ' ' + line.strip()).strip()
            continue
        key, sep, value = line.partition(':')
        if sep:
            value = value.strip().strip('"')
            current = key.strip() if value in ('|', '>', '|-', '>-', '') else None
            fields[key.strip()] = '' if current else value
    return fields


def gist(description, limit=120):
    """The trigger part of a description: up to the first ' — ' or sentence end, cut at a word."""
    text = re.sub(r'\s*\(AegisOps-Harness[^)]*\)\s*$', '', description)
    text = re.split(r' — |(?<=[a-z)])\. ', text, maxsplit=1)[0].rstrip('.')
    text = re.sub(r'^Use (when|in|before|after|first|once)\b', lambda m: m.group(0)[4:].capitalize(), text)
    text = text.replace('|', '\\|').replace('<', '&lt;')
    return text if len(text) <= limit else text[:limit].rsplit(' ', 1)[0] + ' …'


def unphased():
    listed = {name for _, cmd, loads in COMMANDS for name in (cmd, *loads)} | {name for name, _ in SUPPORT} | set(COMMAND_FILES)
    present = {p.parent.name for p in (ROOT / 'skills').glob('*/SKILL.md')}
    return sorted(present - listed), sorted(listed - present)


def render():
    skills = {p.parent.name: frontmatter(p) for p in sorted((ROOT / 'skills').glob('*/SKILL.md'))}
    agents = {p.stem: frontmatter(p) for p in sorted((ROOT / 'agents').glob('*.md'))}
    out = ['# How AegisOps-Harness works', '',
           '<!-- Generated by tools/map.py from the plugin sources. Do not edit; run `python3 tools/map.py`. -->',
           '', 'Start with `/aegisops-harness:aidlc` in Claude Code or [Qoder CLI](QODER.md), or `$aidlc` in [Codex](CODEX.md). '
           'Claude Code and Codex CLI can use [DeepSeek](DEEPSEEK.md). Run an individual stage by name or let `aidlc` invoke it. '
           'Approval and documentation commands require user input.', '',
           '## The lifecycle', '', '```text',
           '/aegisops-harness:aidlc <request or pasted spec>     (or each stage on its own)',
           '  specify    spec.md: goal, criteria, constraints, Security   gate: your approval (/aegisops-harness:approve)',
           '  plan       plan.md + tasks.md                               gate: your approval of the plan (approve --plan)',
           '  execute    TDD task by task, one agent                      gate: every done check ticked',
           '  verify     the pinned suite, run now; then one reviewer     gate: a passing test per criterion (JUnit),',
           '                                                                     no open blocker, Verdict: APPROVE',
           '  integrate  PR, CI green, integrate.md                       gate: a result from CI; then the merge',
           '  learn      learn.md, the spec amended, docs promoted        gate: five answers (after the merge)',
           'stop and ask: 3 failed attempts · data deletion or migration · code contradicting the spec · the path gate',
           '```', '',
           '## What enforces what', '',
           '| Layer | What it is | Stops |', '|---|---|---|',
           '| Prompts | skills, agents | nothing: they advise |',
           '| Hooks and local gates | `hooks/`, `aidlc check` | the default path: a session that forgets or takes the short '
           'way. They read files the session can write, so they are a guard rail, not a control |',
           '| CI on a protected branch | `aidlc ci` as a required status check, plus a required review by a person | a '
           'session that writes its own evidence: it cannot write CI\'s result or the base branch\'s config |', '',
           'Pin verification with `aidlc config init`, install the `aidlc-gate` action and require its check in branch protection. '
           'Use `aidlc rules init` for Claude Code and the Qoder package, or `aidlc rules init --runtime codex` for the managed `AGENTS.md` section.',
           '',
           '## Situation → command → what it loads', '',
           '| Situation | Claude Code and Qoder CLI | Codex | Arguments | Loads, in order |', '|---|---|---|---|---|']
    rows = list(COMMANDS) + [(situation, name, ()) for name, situation in COMMAND_FILES.items()]
    for situation, cmd, loads in rows:
        hint = skills[cmd].get('argument-hint', '').replace('|', r'\|')
        chain = ' → '.join(f"`{x}`" for x in loads) or '—'
        out.append(f'| {situation} | `/aegisops-harness:{cmd}` | `${cmd}` | `{hint}` | {chain} |')
    out += ['', '## Support skills (invoked by a stage)', '', '| Skill | Invoked when |', '|---|---|']
    out += [f'| `{name}` | {when} |' for name, when in SUPPORT if name in skills]
    out += ['', '## Agents', '', '| Agent | Job |', '|---|---|']
    out += [f'| `aegisops-harness:{name}` ({meta.get("model", "inherit")}) | {gist(meta.get("description", ""), 110)} |'
            for name, meta in agents.items()]
    out += ['', 'Qoder inherits its session model. Codex uses the [read-only reviewer](CODEX.md#read-only-reviewer) for the same checklists.',
            '', '## Local gates', '', 'Review hook trust in each host before relying on local checks.',
            '', '| Hook | Fires on | Effect |', '|---|---|---|']
    out += [f'| `hooks/{script}` | {event} | {effect} |' for script, event, effect in GATES]
    out += ['', '## Files one feature leaves behind', '', '| File | Read it? | What |', '|---|---|---|',
            '| `docs/specs/<feature>/spec.md` | yes | what and why: goal, constraints, security, criteria |',
            '| `docs/specs/<feature>/plan.md`, `tasks.md` | when planning | approach, trade-offs; the tasks and their order |',
            '| the pull request | yes | the change, the threats checked, the review |',
            '| `README.md`, `review.md`, `integrate.md`, `learn.md` in the spec folder | no | state and what the gates check |',
            '| `.aidlc.json` at the repository root | once, by a person | the verify command every gate trusts; read from '
            'the default branch |',
            '', '## Words', '', '| Term | Meaning |', '|---|---|']
    out += [f'| {term} | {meaning} |' for term, meaning in GLOSSARY]
    out += ['', 'Exact rules: each stage skill carries its own format; `aidlc check <spec>` names what a gate lacks; the hooks say why they block.', '']
    return '\n'.join(out)


def main(argv):
    missing, unknown = unphased()
    if missing or unknown:
        print(f'map.py: skills in no phase: {missing}; rows naming missing skills: {unknown}', file=sys.stderr)
        return 1
    text = render()
    if '--check' in argv:
        current = OUT.read_text() if OUT.exists() else ''
        if current != text:
            print('HOW-IT-WORKS.md is stale: run python3 tools/map.py', file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text)
    print(f'wrote {OUT.relative_to(REPO)} ({len(text.splitlines())} lines)')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
