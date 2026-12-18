#!/usr/bin/env python3
"""Structural checks for the AegisOps-Harness plugin: manifests, frontmatter, bundled path
references and the SessionStart hook. No model, network or plugin-runtime calls.
When --project (default: the current directory) is a git repository other than the
plugin, also warns about repository setup that hides instructions or docs from
worktrees and agents. Those warnings never change the status."""
import argparse
import ast
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

MODELS = {'haiku', 'sonnet', 'opus', 'fable', 'inherit'}
EFFORTS = {'low', 'medium', 'high', 'xhigh', 'max'}
BUNDLED_DIRS = ('rules', 'references', 'skills', 'templates', 'scripts', 'hooks', 'commands', 'agents')
# Prose that the plugin authors and loads; vendored/synced skill docs are excluded.
SCANNED = ('agents', 'commands', 'rules', 'references', 'skills', 'hooks', 'scripts', 'codex')
EXCLUDED = ('skills/synced/',)
# ~/.claude paths that legitimately belong to the user's install, not the plugin.
USER_PATHS = ('settings.json', 'CLAUDE.md', 'state/', 'projects/', 'agent-memory/')
BUNDLED_REF = re.compile(r'(?<![\w./~-])(\$\{CLAUDE_PLUGIN_ROOT\}/)?((?:%s)/[A-Za-z0-9_./-]+\.(?:md|py|sh|json|mjs))'
                         % '|'.join(BUNDLED_DIRS))
USER_REF = re.compile(r'~/\.claude/([A-Za-z0-9_./-]+)')
FRONTMATTER = re.compile(r'\A---\r?\n(.*?)\r?\n---', re.S)
INSTRUCTION_FILES = ('CLAUDE.md', '.claude/CLAUDE.md')
DOC_PROBES = ('docs/README.md', 'docs/specs/x/README.md', 'docs/plans/x.md')


def git(args, cwd):
    try:
        return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return subprocess.CompletedProcess(args, 1, '', '')


def project_warnings(project):
    """Return (repo top-level or None, warnings) for the git repository containing `project`."""
    top = git(['rev-parse', '--show-toplevel'], project)
    if top.returncode:
        return None, []
    top = Path(top.stdout.strip()).resolve()
    warnings = []
    for name in INSTRUCTION_FILES:
        blob = git(['show', 'HEAD:' + name], top)
        if blob.returncode == 0 and not blob.stdout.strip():
            warnings.append('%s is tracked but empty at HEAD; worktrees and fresh checkouts get no project '
                            'instructions. Commit its content.' % name)
    rules = [p for p in (top / '.claude' / 'rules').rglob('*') if p.is_file()]
    if rules and not git(['ls-files', '--', '.claude/rules'], top).stdout.strip():
        probe = rules[0].relative_to(top).as_posix()
        state = 'ignored' if git(['check-ignore', '-q', '--', probe], top).returncode == 0 else 'untracked'
        warnings.append('.claude/rules/ is %s; its rules exist only in this checkout, not in worktrees or '
                        'clones. Track them, or cite their absolute paths in dispatch prompts.' % state)
    ignored = git(['check-ignore', '--', *DOC_PROBES], top).stdout.split()
    if ignored:
        warnings.append('docs/ paths are ignored by git (%s), e.g. by core.excludesFile; specs and living docs '
                        'will not be tracked. Add !/docs/ and !/docs/** to the repo .gitignore.' % ', '.join(ignored))
    return top, warnings


# What an install pays for: every file here is copied to every user.
# Codex packages the 12 translated skill entry points alongside the unchanged Claude sources.
BUDGET = {'files': 80, 'kb': 800}
TEXT_SUFFIXES = {'.md', '.py', '.sh', '.json', '.mjs', '.cjs', '.js', '.html', ''}


def package_files(root):
    return [p for p in sorted(root.rglob('*')) if p.is_file() and '__pycache__' not in p.parts
            and p.name != '.DS_Store' and not p.relative_to(root).as_posix().startswith(EXCLUDED)]


def package_findings(root):
    """Errors for what the package costs an install: the budget, and a rule, reference or skill file that nothing
    names (those folders are never auto-loaded, so an unnamed file is dead weight in every install; `rules/` is
    copied whole into a project by `aidlc rules init`, which reads the folder)."""
    files = package_files(root)
    errors, kb = [], sum(p.stat().st_size for p in files) / 1024
    if len(files) > BUDGET['files'] or kb > BUDGET['kb']:
        errors.append('package budget exceeded: %d files, %.0f KB (budget %d files, %d KB): move what is not loaded '
                      'at run time out of the plugin folder, or raise BUDGET in tools/check-setup.py with the reason'
                      % (len(files), kb, BUDGET['files'], BUDGET['kb']))
    corpus = {}
    for path in files:
        if path.suffix in TEXT_SUFFIXES:
            corpus[path] = path.read_text(errors='replace')
    commands = root / 'scripts' / 'aidlc_lib' / 'commands.py'  # a plugin has no rules/ component: `aidlc rules init` copies the folder
    loads_rules = commands.is_file() and 'PLUGIN_RULES' in commands.read_text(errors='replace')
    for path in files:
        rel = path.relative_to(root).as_posix()
        top = rel.split('/')[0]
        if top == 'rules' and loads_rules:
            continue
        if not (top in ('rules', 'references') or (top == 'skills' and path.name != 'SKILL.md')) \
                or path.suffix not in TEXT_SUFFIXES:
            continue
        stem = re.escape(rel[:-len(path.suffix)] if path.suffix else rel)
        named = re.compile(stem + r'(?![\w-])|/' + re.escape(path.name) + r'(?![\w-])')
        folder = path.parent if top == 'skills' else None  # a skill names its own siblings by bare file name
        if not any(other != path and (named.search(text) or (folder and other.parent == folder
                                                             and path.name in text))
                   for other, text in corpus.items()):
            errors.append('%s is named by no other file in the plugin: wire it from a skill, command, agent or hook, '
                          'or delete it' % rel)
    return errors


def repo_root(root):
    """The repository that holds this plugin folder (it carries the marketplace manifest), or None for an installed
    copy, where the README, changelog and evals do not exist."""
    top = root.parent.parent
    return top if (top / '.claude-plugin' / 'marketplace.json').is_file() else None


def scanned_files(root):
    for directory in SCANNED:
        for path in (root / directory).rglob('*'):
            rel = path.relative_to(root).as_posix()
            if path.is_file() and path.suffix in {'.md', '.py', '.sh', ''} and not rel.startswith(EXCLUDED) \
                    and '__pycache__' not in rel:
                yield path, rel
    repo = repo_root(root)
    if repo and (repo / 'README.md').is_file():
        yield repo / 'README.md', 'README.md'


def frontmatter(path):
    match = FRONTMATTER.match(path.read_text())
    return match.group(1) if match else None


def simple_fields(block):
    return {k.strip(): v.strip().strip('"\'') for k, v in
            (line.split(':', 1) for line in block.splitlines() if ':' in line and not line.startswith((' ', '-')))}


def yaml_errors(paths):
    ruby = shutil.which('ruby')
    if not ruby:
        return None
    script = r'''
require 'yaml'; require 'json'
errors = []
JSON.parse(STDIN.read).each do |path|
  begin
    m = File.read(path).match(/\A---\r?\n(.*?)\r?\n---/m)
    raise 'missing frontmatter' unless m
    data = YAML.safe_load(m[1])
    raise 'expected mapping' unless data.is_a?(Hash)
    raise 'skills must be a YAML list' if data.key?('skills') && !data['skills'].is_a?(Array)
  rescue => e
    errors << path + ': ' + e.message.lines.first.strip
  end
end
puts JSON.generate(errors)
'''
    result = subprocess.run([ruby, '-e', script], input=json.dumps([str(p) for p in paths]),
                            capture_output=True, text=True, timeout=30)
    return ['YAML diagnostics failed: exit %d' % result.returncode] if result.returncode else json.loads(result.stdout)


WORKFLOW = ('Inputs', 'Steps', 'Stop conditions', 'Output')
REFERENCE = ('Use when', 'Guidance', 'Verification')
HOOK_FIELDS = ('Event', 'Inputs', 'Decision', 'Failure', 'Limits')


def outline_errors(body, expected):
    """Read top-level headings only. Spec and report examples have their own headings."""
    headings, empty = [], []
    titles = 0
    fence = None
    for line in body.splitlines():
        if fence:
            if re.fullmatch(r' {0,3}' + fence + fence[0] + r'*\s*', line):
                fence = None
            continue
        opening = re.match(r' {0,3}(`{3,}|~{3,})', line)
        if opening:
            fence = opening[1]
            continue
        heading = re.match(r' {0,3}(#{1,6})(?:[ \t]+|$)(.*)', line)
        if heading and heading[1] == '#':
            titles += 1
            if headings or titles > 1 or not heading[2].strip():
                yield 'use one title before the sections'
        elif heading and heading[1] == '##':
            headings.append(heading[2].strip())
            empty.append(True)
        elif headings and line.strip() and not heading:
            empty[-1] = False
    if fence:
        yield 'unclosed example fence'
    if not re.match(r'# \S', body):
        yield 'start with a title'
    if tuple(headings) != expected:
        yield 'expected ' + ' → '.join(expected) + ', found ' + ' → '.join(headings)
    for name, blank in zip(headings, empty):
        if blank:
            yield 'empty section ' + name


def valid_hint(block):
    """Use the single-line quoted scalar in the command template, even without a YAML parser."""
    hints = re.findall(r'^argument-hint:[ \t]*(.*)$', block, re.M)
    if len(hints) != 1:
        return False
    raw = hints[0].strip()
    if re.fullmatch(r"'(?:[^']|'')*'", raw):
        return bool(raw[1:-1].strip())
    try:
        value = json.loads(raw)
    except ValueError:
        return False
    return isinstance(value, str) and bool(value.strip())


def structure_errors(root):
    """Validate authored and generated files without importing code from the plugin."""
    for pattern, expected in (('skills/*/SKILL.md', WORKFLOW), ('codex/skills/*/SKILL.md', WORKFLOW),
                              ('agents/*.md', ('Permissions', *WORKFLOW)), ('references/**/*.md', REFERENCE)):
        for path in sorted(root.glob(pattern)):
            rel = path.relative_to(root).as_posix()
            if rel.startswith(EXCLUDED):
                continue
            prefix = rel + ': structure — '
            text = path.read_text()
            if expected != REFERENCE:
                match = FRONTMATTER.match(text)
                if not match:
                    yield prefix + 'missing frontmatter'
                    continue
                fields = simple_fields(match[1])
                text = text[match.end():].strip()
                if path.name == 'SKILL.md':
                    if fields.get('name') != path.parent.name:
                        yield prefix + 'name must match the skill directory'
                    if fields.get('user-invocable') != 'false' and not valid_hint(match[1]):
                        yield prefix + 'a slash command needs a nonblank quoted argument-hint'
                elif fields.get('name') != path.stem or not fields.get('tools'):
                    yield prefix + 'use the filename as name and list the allowed tools'
            for error in outline_errors(text, expected):
                yield prefix + error

    for path in sorted((root / 'rules').glob('*.md')):
        blocks = path.read_text().strip().split('\n\n')
        lesson = r'- \*\*\S.*\*\*\n  - Why — \S.*\n  - How — \S.*'
        if (not re.fullmatch(r'# \S.*', blocks[0]) or len(blocks) < 2
                or any(not re.fullmatch(lesson, block) for block in blocks[1:])):
            yield f'{path.relative_to(root)}: structure — use a title and separate action, Why and How bullets'


def hook_contract(source):
    doc = ast.get_docstring(ast.parse(source), clean=False) or ''
    fields = re.findall(r'^([A-Za-z]+): \S', doc, re.M)
    return tuple(fields) == HOOK_FIELDS


def hook_errors(root, path, variable):
    """Adapters run scoped Python commands. The prompt event has no tool matcher."""
    try:
        manifest = json.loads(path.read_text())
    except (OSError, ValueError) as error:
        yield f'{path.name} unreadable: {type(error).__name__}'
        return
    events = manifest.get('hooks') if isinstance(manifest, dict) else None
    if not isinstance(events, dict) or 'PreToolUse' not in events:
        yield f'{path.name}: missing PreToolUse policies'
        return
    if variable == 'QODER_PLUGIN_ROOT' and 'SessionStart' not in events:
        yield f'{path.name}: missing SessionStart path hook'
    if variable in ('PLUGIN_ROOT', 'QODER_PLUGIN_ROOT') and 'UserPromptSubmit' not in events:
        yield f'{path.name}: missing UserPromptSubmit approval hook'
    command = r'python3 "\$\{' + variable + r'\}/hooks/([\w-]+\.py)"'
    for event, groups in events.items():
        if not isinstance(groups, list) or not groups:
            yield f'{path.name}: {event} needs hook groups'
            continue
        for index, group in enumerate(groups):
            label = f'{path.name}: {event}[{index}]'
            handlers = group.get('hooks') if isinstance(group, dict) else None
            if not isinstance(handlers, list) or not handlers:
                yield label + ' needs handlers'
                continue
            matcher = group.get('matcher')
            if event in ('PreToolUse', 'PostToolUse', 'PostToolUseFailure', 'PermissionRequest'):
                if not isinstance(matcher, str) or not matcher.strip():
                    yield label + ' needs a matcher'
                else:
                    try:
                        pattern = re.compile(matcher)
                        if pattern.search('') or pattern.search('unrelated_tool'):
                            yield label + ' needs a scoped matcher'
                    except re.error:
                        yield label + ' needs a scoped matcher with valid syntax'
            for handler in handlers:
                if not isinstance(handler, dict) or handler.get('type') != 'command':
                    yield label + ' needs a command hook'
                    continue
                timeout = handler.get('timeout')
                if type(timeout) is not int or timeout <= 0:
                    yield label + ' needs a positive timeout'
                target = re.fullmatch(command, str(handler.get('command', '')))
                if not target or not (root / 'hooks' / target[1]).is_file():
                    yield label + f' needs a bundled Python hook under {variable}/hooks'


def version_drift(repo, version):
    """plugin.json holds the version. A copy in the README, or a changelog that leads with another release, is an
    error: 5.0.0 shipped a README that still said 4.0.0."""
    errors = []
    try:
        for found in re.findall(r'\*\*Version (\d+\.\d+\.\d+)\*\*', (repo / 'README.md').read_text(errors='replace')):
            if found != version:
                errors.append('README.md names version %s; plugin.json says %s (drop the copy or fix it)' % (found, version))
    except OSError:
        pass
    try:
        lead = re.search(r'^## (\d+\.\d+\.\d+)\b', (repo / 'CHANGELOG.md').read_text(errors='replace'), re.M)
        if lead and lead.group(1) != version:
            errors.append('CHANGELOG.md leads with %s; plugin.json says %s' % (lead.group(1), version))
    except OSError:
        pass
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent.parent / 'plugins' / 'aegisops-harness')
    parser.add_argument('--project', type=Path, default=Path.cwd(),
                        help='target project whose git setup is checked (warnings only)')
    args = parser.parse_args()
    root = args.root.resolve()
    errors, warnings = [], []

    # Target project git setup (warnings only; skipped for the plugin's own repository)
    project, project_warn = project_warnings(args.project)
    if project == root:
        project = None
    elif project:
        warnings.extend(project_warn)

    # Manifests
    manifests, repo = {}, repo_root(root)
    for name, folder in (('plugin.json', root), ('marketplace.json', repo)):
        if folder is None:  # an installed copy carries no marketplace manifest
            continue
        try:
            manifests[name] = json.loads((folder / '.claude-plugin' / name).read_text())
        except (OSError, ValueError) as error:
            errors.append('.claude-plugin/%s unreadable: %s' % (name, type(error).__name__))
    map_script = root.parent.parent / 'tools' / 'map.py'
    if map_script.is_file():  # HOW-IT-WORKS.md is generated; stale or a skill in no phase is an error
        result = subprocess.run([sys.executable, str(map_script), '--check'], capture_output=True, text=True,
                                timeout=60, cwd=str(root))
        if result.returncode != 0:
            errors.append((result.stderr.strip() or 'tools/map.py --check failed').splitlines()[-1])
    plugin = manifests.get('plugin.json', {})
    if plugin and not re.fullmatch(r'\d+\.\d+\.\d+', str(plugin.get('version', ''))):
        errors.append('plugin.json version must be semver')
    for entry in manifests.get('marketplace.json', {}).get('plugins', []):
        if 'version' in entry and entry['version'] != plugin.get('version'):
            errors.append('marketplace.json version differs from plugin.json')
    if repo:
        errors.extend(version_drift(repo, str(plugin.get('version', ''))))
    # Codex uses the compatibility overlay so Claude keeps its original `skills/` sources.
    codex_manifest_path = root / '.codex-plugin' / 'plugin.json'
    if codex_manifest_path.is_file():
        try:
            codex_manifest = json.loads(codex_manifest_path.read_text())
            if codex_manifest.get('name') != plugin.get('name') or codex_manifest.get('version') != plugin.get('version'):
                errors.append('.codex-plugin/plugin.json identity/version differs from root plugin.json')
            skill_ref = codex_manifest.get('skills', '')
            hook_ref = codex_manifest.get('hooks', '')
            if not isinstance(skill_ref, str) or not skill_ref.startswith('./') or '..' in Path(skill_ref).parts:
                errors.append('.codex-plugin/plugin.json skills path must be a safe ./ path')
            else:
                codex_skills = (root / skill_ref[2:]).resolve()
                if root not in codex_skills.parents:
                    errors.append('.codex-plugin/plugin.json skills path escapes the plugin root')
                else:
                    codex_files = sorted(codex_skills.glob('*/SKILL.md'))
                    canonical = {p.parent.name for p in (root / 'skills').glob('*/SKILL.md')
                                 if p.parent.name != 'synced'}
                    if not canonical or {p.parent.name for p in codex_files} != canonical:
                        errors.append('Codex adapter must package exactly the canonical skills')
                    for path in codex_files:
                        block = frontmatter(path)
                        fields = simple_fields(block) if block is not None else {}
                        if fields.get('name') != path.parent.name or not fields.get('description'):
                            errors.append(f'{path.relative_to(root)}: Codex skill name/description is invalid')
            if not isinstance(hook_ref, str) or not hook_ref.startswith('./') or '..' in Path(hook_ref).parts:
                errors.append('.codex-plugin/plugin.json hooks path must be a safe ./ path')
            else:
                hook_path = (root / hook_ref[2:]).resolve()
                if root not in hook_path.parents or not hook_path.is_file():
                    errors.append('.codex-plugin/plugin.json hooks path is missing or escapes the plugin root')
                else:
                    errors.extend(hook_errors(root, hook_path, 'PLUGIN_ROOT'))
        except (OSError, ValueError, TypeError) as error:
            errors.append('.codex-plugin/plugin.json or its references are invalid: ' + type(error).__name__)
    errors.extend(hook_errors(root, root / 'hooks/hooks.json', 'CLAUDE_PLUGIN_ROOT'))
    # Frontmatter
    agents = sorted((root / 'agents').glob('*.md'))
    skills = sorted((root / 'skills').glob('*/SKILL.md'))
    commands = sorted((root / 'commands').glob('*.md'))
    for path in agents + skills + commands:
        block = frontmatter(path)
        rel = path.relative_to(root).as_posix()
        if block is None:
            errors.append(rel + ': missing frontmatter')
            continue
        fields = simple_fields(block)
        if 'description' not in fields:
            errors.append(rel + ': missing description')
        if path in agents + skills and 'name' not in fields:
            errors.append(rel + ': missing name')
        if path in agents:
            if fields.get('model') not in MODELS:
                errors.append(rel + ': model must be a family alias (latest release), got %r' % fields.get('model'))
            if fields.get('effort', 'high') not in EFFORTS:
                errors.append(rel + ': unsupported effort %r' % fields.get('effort'))
    parsed = yaml_errors(agents + skills + commands)
    if parsed is None:
        warnings.append('Ruby unavailable; full YAML parsing skipped.')
    else:
        errors.extend(e.replace(str(root) + '/', '') for e in parsed)

    # Path references
    checked = 0
    for path, rel in scanned_files(root):
        text = path.read_text(errors='replace')
        for match in USER_REF.finditer(text):
            target = match[1].rstrip('.')
            if not target.startswith(USER_PATHS):
                errors.append('%s: user-home path ~/.claude/%s — bundled files must be plugin-relative' % (rel, target))
        # ${CLAUDE_PLUGIN_ROOT} is substituted only in agent/command bodies and SKILL.md files.
        substituted = rel.startswith(('agents/', 'commands/')) or path.name == 'SKILL.md'
        if '${CLAUDE_PLUGIN_ROOT}' in text and not substituted and rel.endswith('.md') and rel != 'README.md':
            errors.append('%s: ${CLAUDE_PLUGIN_ROOT} is not substituted in Read-loaded files; use plugin-relative paths' % rel)
        for match in BUNDLED_REF.finditer(text):
            prefixed, target = bool(match[1]), match[2].rstrip('.')
            if re.search(r'[<>{}*]|YYYY|NNNN', target):
                continue
            checked += 1
            if prefixed:
                if not (root / target).exists():
                    errors.append('%s: ${CLAUDE_PLUGIN_ROOT}/%s does not exist at the plugin root' % (rel, target))
            elif not (root / target).exists() and not (path.parent / target).exists():
                errors.append('%s: missing bundled reference %s' % (rel, target))

    # Every bundled file must ship: a personal core.excludesFile pattern (e.g. `cdk*`) can keep one out of every
    # release while it still works in the author's checkout. Only meaningful when the root is its own repository.
    top = git(['rev-parse', '--show-toplevel'], root)
    if top.returncode == 0 and Path(top.stdout.strip()).resolve() in (root, repo):
        shipped = [p.relative_to(root).as_posix() for d in SCANNED + ('.claude-plugin',) for p in (root / d).rglob('*')
                   if p.is_file() and '__pycache__' not in p.parts and p.name != '.DS_Store'
                   and not p.relative_to(root).as_posix().startswith(EXCLUDED)]
        ignored = git(['check-ignore', '--no-index', '--', *shipped], root).stdout.split() if shipped else []
        for rel in ignored:
            errors.append('%s is ignored by git (check `git check-ignore -v %s`), so it never ships; add a `!` '
                          'exception to the repository .gitignore' % (rel, rel))

    errors.extend(package_findings(root))
    errors.extend(structure_errors(root))

    # Hooks compile, and every skill/command name the autopilot can point the session to exists in the plugin.
    for path in sorted((root / 'hooks').glob('*.py')):
        try:
            source = path.read_text()
            compile(source, str(path), 'exec')
            if not hook_contract(source):
                errors.append(f'{path.relative_to(root)}: structure — expected docstring fields ' + ', '.join(HOOK_FIELDS))
        except (SyntaxError, ValueError, OSError) as error:
            errors.append('%s does not compile: %s' % (path.relative_to(root).as_posix(), error))
    invocable = {p.parent.name for p in skills} | {p.stem for p in commands}
    referenced = set()
    for path, rel in scanned_files(root):
        for name in re.findall(r'(?<![\w-])aegisops-harness:([a-z0-9][a-z0-9-]*[a-z0-9])', path.read_text(errors='replace')):
            referenced.add((name, rel))
    agent_names = {p.stem for p in agents}
    for name, rel in sorted(referenced):
        if name not in invocable | agent_names and name != 'aegisops-harness':
            errors.append('%s: aegisops-harness:%s is not a skill, command or agent of this plugin' % (rel, name))

    # Plugin agents are registered as `aegisops-harness:<name>`: a bare name sent as subagent_type fails with
    # "Agent type '<name>' not found". Text the model reads must name them with the prefix.
    if agent_names:
        bare = re.compile(r'(?<![:\w/.-])(%s)(?![\w-]|\.md)' % '|'.join(map(re.escape, sorted(agent_names))))
        for path, rel in scanned_files(root):
            if not (rel.endswith('.md')):
                continue
            for number, line in enumerate(path.read_text(errors='replace').splitlines(), 1):
                if rel.startswith('agents/') and line.startswith('name:'):
                    continue
                for match in bare.finditer(line):
                    errors.append('%s:%d: agent %s must be named aegisops-harness:%s (plugin agents are namespaced)'
                                  % (rel, number, match[1], match[1]))

    print(json.dumps({'status': 'PASS' if not errors else 'FAIL', 'version': plugin.get('version'),
                      'agents': len(agents), 'skills': len(skills), 'commands': len(commands),
                      'bundled_references_checked': checked, 'project': str(project) if project else None,
                      'errors': errors, 'warnings': warnings,
                      'limits': 'Structure only; no model/API run or behavioral review.'}, indent=2))
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
