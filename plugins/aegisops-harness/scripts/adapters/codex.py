"""Codex skill paths, rules and isolated review commands."""
import re

from . import checked, render_blocks

REVIEW = 'python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/codex-review.py" <slug>'


def render(name, text):
    text = render_blocks(name, text, 'Codex', '$approve',
                         '4. **Layer 2.** Save `git rev-parse HEAD` as `<round-1-sha>`. '
                         f'Run `{REVIEW} --base <default-branch-ref> --round 1` in a fresh read-only process.')
    text = text.replace('${CLAUDE_PLUGIN_ROOT}', '${AEGISOPS_HARNESS_PLUGIN_ROOT}')
    text = re.sub(r'/?aegisops-harness:([a-z][a-z0-9-]*)', r'$\1', text)
    text = text.replace('with the Skill tool', 'using the named Codex skill').replace('(Skill tool)', '(Codex skill)')
    text = text.replace('Bash timeout', 'command timeout')
    text = text.replace('`.claude/rules/conventions.md` or `incidents.md` of the repository (`aidlc rules init` makes them)',
                        'the repository-owned part of `AGENTS.md` outside the managed rules')
    text = text.replace('`.claude/rules/` when it exists', 'the managed rules section when present')
    text = text.replace('`.claude/rules/`', '`AGENTS.md`').replace('aidlc rules init`', 'aidlc rules init --runtime codex`')
    text = text.replace('dispatch one `$code-reviewer` in the foreground with `mode: readiness` and the spec folder.',
                        f'run `{REVIEW} --mode readiness` in a fresh read-only process.')
    text = text.replace('re-dispatch once', 'repeat the readiness review once')
    text = text.replace('dispatch the reviewer on the fix diff with `round: 2`',
                        f'keep the outstanding findings in `review.md` and run `{REVIEW} --base <round-1-sha> --round 2`')
    text = text.replace('dispatch `$code-reviewer` once on the diff',
                        f'commit the fix and run `{REVIEW} --mode fix --bug "<short non-sensitive summary>" '
                        '--base <default-branch-ref>` with an unused slug in a fresh read-only process')
    return checked(name, text, ('$code-reviewer', 'aegisops-harness:'))
