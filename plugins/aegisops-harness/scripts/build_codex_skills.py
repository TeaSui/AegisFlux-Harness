#!/usr/bin/env python3
"""Build the Codex skill adapter from the canonical Claude skill sources.

The canonical files own the workflow. Translate host tools, paths, review commands
and the explicit approval flow required by the Codex hooks.
"""
from pathlib import Path
import re
import sys


PLUGIN = Path(__file__).resolve().parents[1]
SOURCE = PLUGIN / 'skills'
DEST = PLUGIN / 'codex' / 'skills'


def approval_instructions(text):
    """Only an explicit $approve prompt creates an intent in hooks/codex-approval.py."""
    text = text.replace('; step 5 records `--delegated`', '')
    text = text.replace('; or: <name> (delegated in request)', '')
    text = re.sub(r'(?m)^   - Delegated input: `aidlc approve .*\n', '', text)
    text = re.sub(r'(?m)^   - Ask `Approve (spec|plan) .* as written\?`\..*',
                  lambda m: '   - Wait for the user to type `$approve <slug>' +
                  (' --plan' if m[1] == 'plan' else '') + '` as a standalone prompt, even on delegated input.', text)
    text = re.sub(r'(?m)^A casual "ok".*',
                  'Require the user’s standalone `$approve <slug> [--plan]` prompt. The intent is single-use '
                  'and expires in five minutes.', text)
    text = re.sub(r'(?m) Input that hands the decisions over .*--delegated`.*',
                  ' Wait for the user’s `$approve` prompt at each gate, including delegated requests.', text)
    return re.sub(r'Ask `Approve spec <slug> as amended\?`.*?with no stage change\.',
                  'Wait for `$approve <slug>` or `$approve <slug> --plan` from the user. Record it without advancing.', text)


def adapt(text):
    """Keep headings, examples and lifecycle semantics in the canonical skill."""
    text = text.replace('${CLAUDE_PLUGIN_ROOT}', '${AEGISOPS_HARNESS_PLUGIN_ROOT}')
    text = re.sub(r'/?aegisops-harness:([a-z][a-z0-9-]*)', r'$\1', text)
    text = text.replace('Atlassian Rovo (search, then fetch)', 'connected project sources when available')
    text = text.replace('then Rovo', 'then connected project sources when available')
    text = text.replace('with the Skill tool', 'using the named Codex skill').replace('(Skill tool)', '(Codex skill)')
    text = re.sub(r'`AskUserQuestion` call of up to 4 questions(?: per round)?',
                  'round of up to 4 questions', text)
    text = text.replace('Bash timeout', 'command timeout').replace('`Monitor`', 'foreground polling')

    # Track session progress separately from the spec's task graph.
    text = re.sub(r'(?m)^\*\*Show progress\.\*\* .*`TaskCreate`.*$',
                  '**Show progress.** Track each remaining stage in the session plan. Mark it complete only '
                  'when its gate passes. Keep the Execute stage visible alongside its tasks.', text)
    text = re.sub(r'(?m)^(\d+\. \*\*Show the work\.\*\*) .*`TaskCreate`.*$',
                  r'\1 Track each `tasks.md` task by its T<n> ID. Report completion after all its checks pass.', text)

    # The Codex rule section is managed. Team lessons belong outside it.
    text = text.replace('`.claude/rules/conventions.md` or `incidents.md` of the repository (`aidlc rules init` makes them)',
                        'the repository-owned part of `AGENTS.md` outside the managed rules')
    text = text.replace('`.claude/rules/` when it exists', 'the managed rules section when present')
    text = text.replace('.claude/rules/', 'AGENTS.md').replace('aidlc rules init`', 'aidlc rules init --runtime codex`')
    text = re.sub(r'(?m)^([ ]*- )(?:Then make Claude Code load it:|If `CLAUDE.md` lacks).*',
                  r'\1Codex loads `AGENTS.md` automatically. Preserve the managed rules section.', text)
    text = text.replace('`AGENTS.md` written, and whether `CLAUDE.md` was created or got its `@AGENTS.md` line.',
                        '`AGENTS.md` written and existing team notes preserved.')

    review = 'python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/codex-review.py" <slug>'
    text = text.replace('dispatch one `$code-reviewer` in the foreground with `mode: readiness` and the spec folder.',
                        f'run `{review} --mode readiness` in a fresh read-only process.')
    text = text.replace('re-dispatch once', 'repeat the readiness review once')
    text = re.sub(r'\*\*Layer 2: dispatch one `\$code-reviewer`\*\*.*',
                  '**Layer 2.** Save `git rev-parse HEAD` as `<round-1-sha>`. '
                  f'Run `{review} --base <default-branch-ref> --round 1` in a fresh read-only process.', text)
    text = text.replace('dispatch the reviewer on the fix diff with `round: 2`',
                        f'keep the outstanding findings in `review.md` and run `{review} --base <round-1-sha> --round 2`')
    text = text.replace('dispatch `$code-reviewer` once on the diff',
                        'commit the fix and run '
                        f'`{review} --mode fix --bug "<short non-sensitive summary>" --base <default-branch-ref>` '
                        'with an unused slug in a fresh read-only process')
    return approval_instructions(text)


def main():
    errors = []
    names = {p.parent.name for p in SOURCE.glob('*/SKILL.md') if p.parent.name != 'synced'}
    if not names:
        errors.append('missing canonical skills')
    for stale in sorted(DEST.glob('*/SKILL.md')):
        if stale.parent.name not in names:
            errors.append(f'{stale.relative_to(PLUGIN)} has no canonical skill')
    for name in sorted(names):
        source = SOURCE / name / 'SKILL.md'
        target = DEST / name / 'SKILL.md'
        canonical = source.read_text(encoding='utf-8')
        outputs = {target: adapt(canonical)}
        policy = target.parent / 'agents' / 'openai.yaml'
        metadata = canonical.split('\n---\n', 1)[0]
        if name == 'approve' or re.search(r'^disable-model-invocation:\s*true\s*$', metadata, re.M):
            outputs[policy] = 'policy:\n  allow_implicit_invocation: false\n'
        elif policy.is_file() and 'allow_implicit_invocation: false' in policy.read_text(encoding='utf-8'):
            errors.append(f'{policy.relative_to(PLUGIN)}: remove the stale explicit invocation policy')
        for path, expected in outputs.items():
            if '--check' in sys.argv:
                if not path.is_file() or path.read_text(encoding='utf-8') != expected:
                    errors.append(f'{path.relative_to(PLUGIN)} is stale; run scripts/build_codex_skills.py')
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(expected, encoding='utf-8')
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        return 1
    print(f'OK {len(names)} Codex skills ' + ('match canonical sources' if '--check' in sys.argv else 'generated'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
