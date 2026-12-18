#!/usr/bin/env python3
"""Event: Qoder PreToolUse for Bash, Skill and GitHub MCP merges.
Inputs: Inspect the command, session, working directory, approval intent and branch-bound specs.
Decision: Exit 2 for an invalid approval, a failed integration gate or a PR head mismatch.
    Check the current branch or its detached worktree. Unbound branches have no lifecycle gate.
Failure: Approval errors block. A merge lookup failure can fall back to the checkout or warn and continue.
Limits: Direct pushes and tools that omit the event require protected branches and independent CI.
    AEGISOPS_HARNESS_APPROVE_GUARD and AEGISOPS_HARNESS_INTEGRATE_GATE can disable the local checks.
"""
import importlib.util
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

# `gh pr merge`, `scripts/pr.py merge` (GitHub or Bitbucket), or a raw POST to Bitbucket's merge endpoint.
MERGE = re.compile(r'(^|[;&|\s])gh\s+pr\s+merge\b|pr\.py["\']?\s+merge\b'
                   r'|\bcurl\b[^;&|]*api\.bitbucket\.org/[^;&|\s]*/pullrequests/\d+/merge')
PR_REF = re.compile(r'\d+|https?://\S+/pull(?:-requests|requests)?/\d+\S*')
HERE = pathlib.Path(__file__).resolve().parent
PLUGIN_ROOT = HERE.parent

# -- approve guard -----------------------------------------------------------------------------------------------
SUBCOMMANDS = ('status', 'check', 'advance', 'next', 'verify', 'ci', 'config', 'approve', 'init')


def approve_calls(command):
    """[argument list] of every `aidlc.py approve ...` in a shell command, read as the other gates read it."""
    try:
        spec = importlib.util.spec_from_file_location('aegisops_harness_invocations', HERE / 'invocations.py')
        inv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(inv)
        commands = inv.simple_commands(command.replace('\\\n', ' '))
    except Exception:
        if 'aidlc.py' in command and 'approve' in command:
            raise
        commands = []
    calls = []
    for tokens in commands:
        for index, token in enumerate(tokens):
            if pathlib.PurePosixPath(token.replace('\\', '/')).name != 'aidlc.py':
                continue
            rest = tokens[index + 1:]
            # the first word that names a subcommand, whatever options (and their values) come before it
            at = next((i for i, word in enumerate(rest) if word in SUBCOMMANDS), None)
            if at is not None and rest[at] == 'approve':
                calls.append(rest[at + 1:])
    return calls


def run(args, cwd, timeout=20):
    try:
        result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def merge_target(command):
    """The PR argument of the first merge command, or None for the current branch."""
    found = MERGE.search(command)
    curl = re.search(r'/pullrequests/(\d+)/merge', found.group(0))
    if curl:
        return curl.group(1)
    try:
        words = shlex.split(command[found.start():], posix=True)
    except ValueError:
        words = command.split()
    start = next((i + 1 for i, w in enumerate(words) if w == 'merge'), len(words))
    args, skip = [], False
    for word in words[start:]:
        if word in ('&&', '||', ';', '|'):
            break
        if skip:
            skip = False
            continue
        if word.startswith('-'):
            skip = word in ('-t', '--subject', '-b', '--body', '-F', '--body-file', '-A', '--author-email',
                            '--match-head-commit', '-R', '--repo', '--strategy')
            continue
        args.append(word)
    raw = command[MERGE.search(command).end():]
    if re.search(r'[$`]', raw.split('&&')[0].split(';')[0]):
        return '$'  # a variable or substitution: the gate cannot know which PR it is
    return args[0] if args else None


def pr_head(target, cwd):
    """(head branch, head commit) for a PR number, URL or branch, via scripts/pr.py (Bitbucket or gh); (None, None)
    when neither can tell."""
    try:
        pr = load_pr().client(cwd)
        if pr.__class__.__name__ == 'Bitbucket':
            found = pr.find(target)
            return (found['head'], found['head_sha']) if found else (None, None)
    except Exception:  # missing credentials or API down: let the merge through as before
        return None, None
    gh = os.environ.get('AIDLC_GH') or 'gh'
    out = run([gh, 'pr', 'view', target, '--json', 'headRefName,headRefOid'], cwd)
    try:
        data = json.loads(out or '')
        return data.get('headRefName'), data.get('headRefOid')
    except (ValueError, AttributeError):
        # Older fakes and gh versions may print the branch name alone.
        return (out.splitlines()[0].strip() if out else None), None


def load_pr():
    spec = importlib.util.spec_from_file_location('aegisops_harness_pr', PLUGIN_ROOT / 'scripts' / 'pr.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_engine():
    spec = importlib.util.spec_from_file_location('aegisops_harness_aidlc', PLUGIN_ROOT / 'scripts' / 'aidlc.py')
    aidlc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(aidlc)
    return aidlc


def problems_in(aidlc, root, branch):
    """Gate findings for every spec bound to `branch` in the checkout at `root`."""
    problems = []
    for path in aidlc.specs_for_branch(str(root), branch):
        stage = aidlc.stage(path)
        rel = pathlib.Path(path).resolve().relative_to(pathlib.Path(root).resolve()).as_posix()
        failures = [m for level, m in aidlc.check(path, 'integrated') if level == 'FAIL']
        if failures:
            problems.append((rel, stage, failures))
    return problems


def in_worktree(top, ref, fn):
    """Run fn(path) on a temporary detached checkout of `ref`, so the gate sees the branch being merged."""
    tmp = tempfile.mkdtemp(prefix='AegisOps-Harness-integrate-gate-')
    try:
        if run(['git', 'worktree', 'add', '--detach', '--quiet', tmp, ref], top, timeout=120) is None:
            raise RuntimeError(f'could not check out {ref}')
        return fn(tmp)
    finally:
        run(['git', 'worktree', 'remove', '--force', tmp], top, timeout=60)
        shutil.rmtree(tmp, ignore_errors=True)


def deny(lines):
    sys.stderr.write('\n'.join(lines) + '\n')
    return 2


MCP_MERGE = re.compile(r'mcp__.+__(merge_pull_request|enable_pr_auto_merge)')


def merge_of(payload):
    """(True, target) when this tool call merges a pull request: read from the command, with the 5.0.0 text match on
    the unquoted text as the floor (a mention inside a string or a written file merges nothing), or from a GitHub MCP
    merge tool. target: PR number, URL or branch; None = the current branch; '$' = cannot be known."""
    tool, tool_input = str(payload.get('tool_name')), payload.get('tool_input') or {}
    if MCP_MERGE.fullmatch(tool):
        number = next((tool_input[key] for key in ('pullNumber', 'pull_number', 'number') if tool_input.get(key)), None)
        return True, '$' if number is None else str(number)
    if tool != 'Bash':
        return False, None
    text = str(tool_input.get('command', ''))
    try:
        spec = importlib.util.spec_from_file_location('aegisops_harness_invocations',
                                                      pathlib.Path(__file__).with_name('invocations.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        merging, target = module.merges_pull_request(text)
        if merging:
            return (True, '*') if len(module.merge_targets(text)) > 1 else (True, target)
        text = module.unquoted(text)
    except Exception:  # the parser itself failed: the whole text is the floor
        pass
    return (True, merge_target(text)) if MERGE.search(text) else (False, None)


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    if not isinstance(payload, dict):
        return 0
    if payload.get('tool_name') == 'Skill':
        name = str((payload.get('tool_input') or {}).get('skill', '')).strip().lower()
        if name.split(':')[-1] == 'approve' and os.environ.get('AEGISOPS_HARNESS_APPROVE_GUARD', '').lower() != 'off':
            return deny(['approve-guard: the user must type /aegisops-harness:approve <slug> [--plan].'])
        return 0
    if payload.get('tool_name') == 'Bash' and os.environ.get('AEGISOPS_HARNESS_APPROVE_GUARD', '').lower() != 'off':
        try:
            calls = approve_calls(str((payload.get('tool_input') or {}).get('command', '')))
            if calls:
                import approval
                code, reason = approval.consume(payload, os.environ.get('QODER_PLUGIN_DATA'), calls)
                if code:
                    return deny([reason])
        except Exception:
            return deny(['approve-guard: could not validate the Qoder approval command'])
    if os.environ.get('AEGISOPS_HARNESS_INTEGRATE_GATE', '').lower() == 'off':
        return 0
    merging, target = merge_of(payload)
    if not merging:
        return 0
    cwd = payload.get('cwd') or None
    top = run(['git', 'rev-parse', '--show-toplevel'], cwd)
    if not top:
        return 0
    if target == '*':
        return deny(['integrate-gate: this command merges more than one pull request, and the gate checks one at a time. '
                     'Run one merge per command.'])
    if target == '$':
        return deny(['integrate-gate: the merge command names its PR through a variable or command substitution, so the gate '
                     'cannot check which change integrates. Run it with a literal PR number or branch.'])
    current = run(['git', 'rev-parse', '--abbrev-ref', 'HEAD'], top)
    oid, unresolved = None, False
    if target is None:
        branch = current
        _, oid = pr_head(current, top) if current else (None, None)
    elif PR_REF.fullmatch(target):
        branch, oid = pr_head(target, top)
        if not branch:  # no gh, or not signed in: the session is normally on the branch it merges
            branch, unresolved = current, True
    else:
        branch = target
        _, oid = pr_head(target, top)
    if not branch:
        return 0
    try:
        aidlc = load_engine()
        if branch == current:
            head = run(['git', 'rev-parse', 'HEAD'], top)
            if oid and head and not head.startswith(oid) and aidlc.specs_for_branch(top, branch):  # Bitbucket: short hash
                return deny([f'integrate-gate: the PR head ({oid[:12]}) is not the commit checked here ({head[:12]}); '
                             'push or pull so the verified code is what merges, then retry.'])
            problems = problems_in(aidlc, top, branch)
        else:
            ref = oid if oid and run(['git', 'cat-file', '-e', oid + '^{commit}'], top) is not None else branch
            if run(['git', 'rev-parse', '--verify', '--quiet', ref + '^{commit}'], top) is None:
                sys.stderr.write(f'integrate-gate: {branch} is not available locally; fetch it to let the gate check it.\n')
                return 0
            problems = in_worktree(top, ref, lambda path: problems_in(aidlc, path, branch))
    except Exception as error:  # never block a merge on the gate's own failure
        sys.stderr.write(f'integrate-gate: skipped ({type(error).__name__}); run `aidlc check <spec> --to integrated` yourself.\n')
        return 0
    if not problems:
        return 0
    cli = f'python3 "{PLUGIN_ROOT}/scripts/aidlc.py"'
    lines = [f'integrate-gate: branch {branch} carries a spec that has not passed the `integrated` gate:']
    if unresolved:
        lines.insert(0, f'integrate-gate: pull request {target} could not be resolved to its branch (no gh here, or not '
                        f'signed in); judged by the checked-out branch {branch}.')
    for rel, stage, findings in problems:
        lines.append(f'  {rel} (stage {stage}):')
        lines.extend(f'    - {finding}' for finding in findings[:8])
    lines.append(f'Finish the integrate stage (/aegisops-harness:integrate): write integrate.md (GO, rollback, post-release '
                 f'verification), then `{cli} advance <spec> integrated`, then merge.')
    return deny(lines)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:  # an unexpected failure must not block the user's merge
        sys.exit(0)
