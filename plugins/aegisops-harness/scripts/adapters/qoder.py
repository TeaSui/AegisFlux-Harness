"""Qoder uses native skills, a read-only agent and rules under .qoder/rules."""
from . import checked, render_blocks


def render(path, text):
    name = path.parent.name
    if path.name == 'SKILL.md':
        text = render_blocks(name, text, 'Qoder CLI', '/aegisops-harness:approve')
        if name == 'approve':
            text = text.replace('argument-hint:', 'disable-model-invocation: true\nargument-hint:')
            text = text.replace('before other commands.', 'before other commands. Use the installed path from SessionStart.')
    elif path.name == 'code-reviewer.md':
        text = text.replace('model: sonnet\neffort: medium\ncolor: blue',
                            'model: inherit\ndisallowedTools: [Write, Edit, Agent]')
        if 'model: inherit' not in text:
            raise ValueError('check the Qoder reviewer model and permissions')
    elif path.name == 'authority.md':
        start = text.index('  - How — Wait for their command')
        end = text.index('- **Never bypass')
        text = (text[:start] + "  - How — Wait for the user's standalone `/aegisops-harness:approve <slug>` or "
                "`/aegisops-harness:approve <slug> --plan`, even for delegated work. "
                "Leave the PR open until they request a merge.\n\n" + text[end:])
    elif path.name == 'documentation-layout.md':
        text = '\n'.join(line.partition(' Examples use Claude Code command names.')[0]
                         for line in text.split('\n'))
        text = text.replace('; CLAUDE.md imports it with `@AGENTS.md`', '')
        text = text.replace('Claude Code imports the index through `@AGENTS.md` in `CLAUDE.md`. Codex loads',
                            'Qoder CLI loads')
        text = text.replace('team instructions and the entire managed Codex rules section, including both marker lines.',
                            'all team instructions and notes verbatim.')
        text = text.replace('either .claude/rules/ for Claude Code or the managed section for Codex', 'in .qoder/rules/')
        text = text.replace(', or `<name> (delegated in request)`', '')
    text = text.replace('CLAUDE_PLUGIN_ROOT', 'QODER_PLUGIN_ROOT').replace('.claude/rules/', '.qoder/rules/')
    return checked(path, text, ('Codex', 'Claude Code', '$approve'))
