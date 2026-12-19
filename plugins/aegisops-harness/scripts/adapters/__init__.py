"""Render the named host sections of the directly installable Claude skill sources."""
import re

BLOCK = re.compile(r'^<!-- host:([a-z-]+) -->\n(.*?)^<!-- /host -->\n', re.M | re.S)
EXPECTED = {
    'aidlc': {'progress', 'delegation'}, 'approve': {'intent'}, 'execute': {'tasks'},
    'specify': {'spec-approval'}, 'plan': {'plan-approval'}, 'verify': {'review'},
    'generate-service-docs': {'load-index', 'index-result'}, 'upgrade-service-docs': {'update-index'},
}


def render_blocks(name, text, host, approve, reviewer=None):
    """Keep the default host's Markdown readable. Reject missing or repeated sections."""
    blocks = [m[1] for m in BLOCK.finditer(text)]
    if set(blocks) != EXPECTED.get(name, set()) or len(blocks) != len(set(blocks)):
        raise ValueError(f'unexpected host sections {blocks}')
    load = f'{host} loads `AGENTS.md` automatically. Preserve the managed rules section and team notes.'
    parts = {
        'progress': '**Show progress.** Track each remaining stage in the session plan. Mark it complete only '
                    'when its gate passes. Keep the Execute stage visible alongside its tasks.',
        'tasks': '2. **Show the work.** Track each `tasks.md` task by its T<n> ID. Report completion after all its checks pass.',
        'delegation': f'   - Wait for the user’s `{approve}` prompt at each gate, including delegated requests.',
        'intent': f'Require the user’s standalone `{approve} <slug> [--plan]` prompt. The intent is single-use '
                  'and expires in five minutes. Stop if the hook cannot confirm it. The user can also record '
                  'approval directly in their terminal.',
        'load-index': '  - ' + load,
        'update-index': '   - ' + load,
        'index-result': '- `AGENTS.md` written and existing team notes preserved.',
    }
    for doc, flag, before, after, slug in [('spec', '', 'proposed', 'specified', '<feature>'),
                                           ('plan', ' --plan', 'specified', 'planned', '<f>')]:
        parts[doc + '-approval'] = (
            f'   - Wait for the user to type `{approve} <slug>{flag}` as a standalone prompt. '
            'Confirm the recorded approval with `aidlc status`.\n'
            f'   - If the approved {doc} is still at `{before}`, run `aidlc advance {slug} {after}`. '
            'Report any gate findings. Changes to approved text require a new approval.')
    if reviewer:
        parts['review'] = reviewer
    text = BLOCK.sub(lambda m: parts[m[1]] + '\n' if m[1] in parts else m[2], text)
    text = text.replace('; step 5 records `--delegated`', '').replace('; or: <name> (delegated in request)', '')
    text = re.sub(r'Ask `Approve spec <slug> as amended\?`.*?with no stage change\.',
                  f'Wait for `{approve} <slug>` or `{approve} <slug> --plan` from the user. Record it without advancing.', text)
    text = text.replace('Atlassian Rovo (search, then fetch)', 'connected project sources when available')
    text = text.replace('then Rovo', 'then connected project sources when available')
    text = text.replace('One `AskUserQuestion` call of up to 4 questions per round', 'Ask up to 4 questions per round')
    text = text.replace('`AskUserQuestion` call of up to 4 questions', 'round of up to 4 questions')
    return text.replace('`Monitor`', 'foreground polling')


def checked(name, text, forbidden=()):
    """A changed host instruction must never silently survive as another host's policy."""
    for token in ('<!-- host:', '<!-- /host', 'CLAUDE_PLUGIN_ROOT', 'CLAUDE.md', '.claude/', 'TaskCreate',
                  'TaskUpdate', 'AskUserQuestion', 'Approve spec <slug> as amended', '--delegated', *forbidden):
        if token in text:
            raise ValueError(f'{name}: unhandled host instruction {token!r}')
    return text
