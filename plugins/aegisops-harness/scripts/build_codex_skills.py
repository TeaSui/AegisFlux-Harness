#!/usr/bin/env python3
"""Build the Codex skill adapter from the canonical Claude skill sources.

The lifecycle instructions stay single-source. This generator changes only runtime
paths, invocation syntax, and Claude-specific progress-tool references.
"""
from pathlib import Path
import re
import sys


PLUGIN = Path(__file__).resolve().parents[1]
SOURCE = PLUGIN / 'skills'
DEST = PLUGIN / 'codex' / 'skills'
NAMES = ('aidlc', 'approve', 'execute', 'fix', 'generate-service-docs', 'integrate', 'learn', 'plan',
         'specify', 'test-driven-development', 'upgrade-service-docs', 'verify')


def adapt(text):
    text = text.replace('${CLAUDE_PLUGIN_ROOT}', '${AEGISOPS_HARNESS_PLUGIN_ROOT}')
    text = text.replace('.claude/rules/', 'AGENTS.md')
    text = text.replace('CLAUDE.md', 'AGENTS.md')
    text = text.replace('Atlassian Rovo (search, then fetch)',
                        'repository or connected project sources (search and fetch when a connector is available)')
    text = text.replace('then Rovo', 'then connected project sources, when available')
    text = re.sub(r'aegisops-harness:([a-z][a-z0-9-]*)', r'$\1', text)
    text = text.replace('/$', '$')
    text = text.replace('TaskCreate', 'record the task in tasks.md')
    text = text.replace('TaskUpdate', 'update tasks.md')
    text = text.replace('Monitor', 'poll the foreground command')
    text = text.replace('Bash timeout', 'command timeout')
    text = text.replace('with the Skill tool', 'using the named Codex skill')
    text = text.replace('(Skill tool)', '(Codex skill)')
    text = text.replace('TaskCreate', 'tasks.md')
    text = text.replace('AskUserQuestion call of up to 4 questions, one per concern, the recommended option first, labelled `(Recommended)`',
                        'one round of up to 4 questions, one per concern, putting the recommended option first and labeling it `(Recommended)`')
    text = text.replace('Then make Codex load it: if there is no AGENTS.md, create one that holds only `@AGENTS.md`; if there is one without that import, add that one line at the end and say so, changing nothing else.',
                        'Codex loads `AGENTS.md` automatically. Never create a self-import or change `CLAUDE.md`.')
    text = text.replace('Then make Claude Code load it: if there is no AGENTS.md, create one that holds only `@AGENTS.md`; if there is one without that import, add that one line at the end and say so, changing nothing else.',
                        'Codex loads `AGENTS.md` automatically. Never create a self-import or change `CLAUDE.md`.')
    text = text.replace('codex exec --sandbox read-only --ask-for-approval never', 'codex exec --sandbox read-only --ephemeral')
    text = re.sub(r'Then make Claude Code load it:.*',
                  'Codex loads `AGENTS.md` automatically. Never create a self-import or change `CLAUDE.md`.', text)
    text = text.replace('`/$approve', '`$approve')
    text = text.replace('the Skill tool', 'the Codex skill selector')
    text = text.replace('`/aegisops-harness:approve', '`$approve')
    text = text.replace('AskUserQuestion', 'a concise user question')
    text = text.replace('one `a concise user question` call of up to 4 questions, one per concern, the recommended option first, labelled `(Recommended)`',
                        'one round of up to 4 questions, one per concern, putting the recommended option first and labeling it `(Recommended)`')
    text = text.replace('One `a concise user question` call of up to 4 questions per round, one per concern (a trade-off with no clear winner, a risk, a task too large), the recommended option first, labelled `(Recommended)`.',
                        'Ask up to 4 questions per round, one per concern (a trade-off with no clear winner, a risk, a task too large), putting the recommended option first and labeling it `(Recommended)`.')
    text = text.replace('**Show progress.** At the start create one task per remaining stage with `record the task in tasks.md` (specify, plan, execute, verify, integrate, learn). `update tasks.md` each to `in_progress` when its stage starts, with one line saying what it does, and `completed` when its gate passes. The `execute` task is never renamed or replaced: the `Execute · T<n>` tasks that stage adds sit beside it.',
                        '**Show progress.** At the start, ensure tasks.md contains one task per remaining stage (specify, plan, execute, verify, integrate, learn). Update each task when its stage starts and when its gate passes. During execute, retain one task per planned task and record each done check there.')
    text = text.replace('One `record the task in tasks.md` per task of `tasks.md`, named `Execute · T<n>: <title>`, added beside the stage task of `aidlc` and never in its place (run alone, there is no stage task); `update tasks.md` to `in_progress` when you start it, `completed` when all its done checks are ticked.',
                        'Track each `tasks.md` task by its existing T<n> ID. Record when it starts and mark it complete only after every done check is ticked.')
    text = text.replace('dispatch one `$code-reviewer` in the foreground with `mode: readiness` and the spec folder.',
                        'run `python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/codex-review.py" <slug> --mode readiness` in a fresh, read-only Codex process.')
    text = text.replace('dispatch one `$code-reviewer` in the foreground, fresh context, with the spec folder path, the diff command (`git diff <default>...HEAD`) and the round (1).',
                        'run `python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/codex-review.py" <slug> --base <default-branch-ref> --round 1` in a fresh Codex process with the `read-only` sandbox.')
    text = text.replace('dispatch the reviewer on the fix diff with `round: 2`.',
                        'run `codex-review.py <slug> --base <default-branch-ref> --round 2` in a fresh `read-only` sandbox.')
    text = text.replace('Then dispatch `$code-reviewer` once on the diff (checklist item acceptance = the bug and its regression test)',
                        'Then run `codex-review.py <slug> --base <default-branch-ref> --round 1` in a fresh `read-only` sandbox (checklist item acceptance = the bug and its regression test)')
    text = text.replace('dispatch `$code-reviewer`', 'run `codex-review.py` in a fresh `read-only` sandbox')
    text = text.replace('**Layer 2: run one isolated read-only reviewer with `codex exec --sandbox read-only --ask-for-approval never`** in the foreground, fresh context, with the spec folder path, the diff command (`git diff <default>...HEAD`) and the round (1).',
                        '**Layer 2: isolated read-only review.** Run `python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/codex-review.py" <slug> --base <default-branch-ref> --round 1` in a fresh Codex process; the helper applies Codex\'s read-only sandbox and fails closed if Codex or its verdict is missing.')
    text = text.replace('**Layer 2: run one isolated read-only reviewer with `codex exec --sandbox read-only --ask-for-approval never`** in the foreground, fresh context, with the spec folder path, the diff command (`git diff <default>...HEAD`) and the round (1).',
                        '**Layer 2: isolated read-only review.** Run `python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/codex-review.py" <slug> --base <default-branch-ref> --round 1` in a fresh Codex process; the helper applies Codex\'s `read-only` sandbox and fails closed if Codex or the verdict is missing.')
    text = text.replace('re-dispatch once', 'run the isolated readiness review once more')
    text = text.replace('Dispatch one `$code-reviewer`',
                        'Run `codex-review.py` in a fresh Codex process with the `read-only` sandbox')
    text = text.replace('dispatch one `$code-reviewer`',
                        'run `codex-review.py` in a fresh Codex process with the `read-only` sandbox')
    text = text.replace('dispatch `$code-reviewer`',
                        'run `codex-review.py` in a fresh Codex process with the `read-only` sandbox')
    text = text.replace('`${AEGISOPS_HARNESS_PLUGIN_ROOT}/agents/code-reviewer.md`',
                        '`${AEGISOPS_HARNESS_PLUGIN_ROOT}/agents/code-reviewer.md`')
    # The engine root is an explicit install-time setting, never inferred from an unrelated cwd.
    text = text.replace('`aidlc` = `python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/aidlc.py"`',
                        '`aidlc` = `python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/aidlc.py"`; set '
                        '`AEGISOPS_HARNESS_PLUGIN_ROOT` to this plugin checkout during Codex installation')
    # Later adaptations below can introduce this source wording again; keep only current CLI flags.
    text = text.replace('codex exec --sandbox read-only --ask-for-approval never',
                        'codex exec --sandbox read-only --ephemeral')
    text = text.replace('run one isolated read-only reviewer with `codex exec --sandbox read-only --ephemeral`',
                        'run `python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/codex-review.py" <slug> --base <default-branch-ref> --round 1`')
    return text


def main():
    errors = []
    for name in NAMES:
        source = SOURCE / name / 'SKILL.md'
        target = DEST / name / 'SKILL.md'
        if not source.is_file():
            errors.append(f'missing canonical skill: {source.relative_to(PLUGIN)}')
            continue
        expected = adapt(source.read_text(encoding='utf-8'))
        if '--check' in sys.argv:
            if not target.is_file() or target.read_text(encoding='utf-8') != expected:
                errors.append(f'{target.relative_to(PLUGIN)} is stale; run scripts/build_codex_skills.py')
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(expected, encoding='utf-8')
            if name == 'approve':
                policy = target.parent / 'agents' / 'openai.yaml'
                policy.parent.mkdir(parents=True, exist_ok=True)
                policy.write_text('policy:\n  allow_implicit_invocation: false\n', encoding='utf-8')
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        return 1
    print(f'OK {len(NAMES)} Codex skills ' + ('match canonical sources' if '--check' in sys.argv else 'generated'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
