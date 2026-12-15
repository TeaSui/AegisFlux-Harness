#!/usr/bin/env python3
"""PreToolUse gate: a PR merge waits until the branch's spec has passed the `integrated` gate.

A merge is read from the command (hooks/invocations.py): `gh pr merge`, `gh api -X PUT …/pulls/N/merge`,
`scripts/pr.py merge`, a curl call to GitHub's or Bitbucket's merge endpoint; and from the tool: a GitHub MCP
`merge_pull_request` or `enable_pr_auto_merge` (hooks.json routes them here), which is how a cloud session merges.
A direct push to the default branch is not a PR merge and is not seen: that is branch protection's job.

A full-workflow change is bound to its branch by `aidlc advance <spec> executing` (README `branch:`). The gate:
- evaluates the spec as it is on the branch being merged: the current checkout when that branch is checked out,
  otherwise a temporary detached worktree of the PR head (or the branch);
- re-checks specs already at `integrated` (code may have changed since);
- refuses a PR whose head is not the commit checked locally, and a PR named through a variable;
- a PR number that cannot be resolved to its branch (no gh, as in a cloud session) is judged by the checked-out branch.
Branches with no bound spec (fast path, chores) are not gated. Blocks only on real findings; an infrastructure error
(gh unavailable, engine unreadable, branch not fetched) lets the merge through with a note. Off with
AEGISOPS_HARNESS_INTEGRATE_GATE=off. Spec: `aidlc check <spec>`.

Also the approve guard: `aidlc approve <spec> [--plan]` records a person's approval, so it passes only when the user's
latest AegisOps-Harness command in the session transcript is `/aegisops-harness:approve` for that spec (with `--plan`
for a plan), or when the user answered "Approve spec|plan <slug> ..." with an "Approve ..." option (each answer once).
`--delegated` passes only when the latest work command's text hands the decisions over. A guard rail for
the default path, not a lock: `aidlc ci` behind branch protection enforces. Off with AEGISOPS_HARNESS_APPROVE_GUARD=off.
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
COMMAND = re.compile(r'<command-name>/?aegisops-harness:([\w-]+)</command-name>')
ARGS = re.compile(r'<command-args>(.*?)</command-args>', re.S)
WORK = ('aidlc', 'specify', 'plan', 'execute', 'verify', 'integrate', 'learn', 'fix')
DELEGATED = re.compile(r"\b(?:do not|don't|dont|never) ask\b|\bnot available for questions\b|\bwithout asking\b"
                       r"|\bno questions\b|\bend[ -]to[ -]end\b", re.I | re.M)
VALUE_OPTIONS = ('--by', '--repo')
SUBCOMMANDS = ('status', 'check', 'advance', 'next', 'verify', 'ci', 'config', 'approve', 'init')


def typed_commands(transcript):
    """[(name, args)] of the AegisOps-Harness commands the user typed in this session, oldest first."""
    found = []
    try:
        lines = pathlib.Path(transcript).read_text(errors='replace').splitlines()
    except (OSError, TypeError, ValueError):
        return found
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict) or entry.get('type') != 'user':
            continue
        content = (entry.get('message') or {}).get('content')
        text = content if isinstance(content, str) else '\n'.join(
            str(p.get('text', '')) for p in content or [] if isinstance(p, dict))
        match = COMMAND.search(text)
        if match:
            args = ARGS.search(text)
            found.append((match.group(1), args.group(1) if args else ''))
    return found


ANSWER = re.compile(r'"Approve (spec|plan) ([\w./-]+)[^"]*"\s*=\s*"Approve\b')


def _text(body):
    return body if isinstance(body, str) else '\n'.join(str(p.get('text', '')) for p in body or [] if isinstance(p, dict))


def answered_approval(transcript, slug, plan, session):
    """True once for each answer in which the user chose "Approve ..." to the question "Approve spec|plan <slug> ...".
    Only the result of an AskUserQuestion call counts (the text of any other tool result, a file or a web page is not the
    user), the slug must match exactly, and an answer is spent when used (state per session; unwritable state refuses)."""
    kind = 'plan' if plan else 'spec'
    try:
        lines = pathlib.Path(transcript).read_text(errors='replace').splitlines()
    except (OSError, TypeError, ValueError):
        return False
    entries = []
    for line in lines:
        try:
            entries.append(json.loads(line))
        except ValueError:
            entries.append(None)
    asked = set()  # ids of the AskUserQuestion calls the model made
    for entry in entries:
        content = (entry.get('message') or {}).get('content') if isinstance(entry, dict) and entry.get('type') == 'assistant' else None
        for part in content if isinstance(content, list) else []:
            if isinstance(part, dict) and part.get('type') == 'tool_use' and part.get('name') == 'AskUserQuestion':
                asked.add(part.get('id'))
    latest = -1
    for number, entry in enumerate(entries):
        content = (entry.get('message') or {}).get('content') if isinstance(entry, dict) and entry.get('type') == 'user' else None
        for part in content if isinstance(content, list) else []:
            if not isinstance(part, dict) or part.get('type') != 'tool_result' or part.get('tool_use_id') not in asked:
                continue
            for match in ANSWER.finditer(_text(part.get('content'))):
                if match.group(1) == kind and pathlib.PurePosixPath(match.group(2).rstrip('/')).name == slug:
                    latest = number
    if latest < 0:
        return False
    state = pathlib.Path.home() / '.claude' / 'state' / 'aegisops-harness' / 'approve' / (re.sub(r'\W', '_', session or 'none') + '.json')
    try:
        spent = json.loads(state.read_text())
    except (OSError, ValueError):
        spent = {}
    if latest <= spent.get(f'{slug}:{kind}', -1):
        return False
    try:
        state.parent.mkdir(parents=True, exist_ok=True)
        temp = state.with_suffix('.tmp')
        temp.write_text(json.dumps({**spent, f'{slug}:{kind}': latest}))
        os.replace(temp, state)
    except OSError:
        return False  # an approval that cannot be marked spent is not granted
    return True


def approve_calls(command, strict=False):
    """[argument list] of every `aidlc.py approve ...` in a shell command, read as the other gates read it."""
    try:
        spec = importlib.util.spec_from_file_location('aegisops_harness_invocations', HERE / 'invocations.py')
        inv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(inv)
        commands = inv.simple_commands(command.replace('\\\n', ' '))
    except Exception:
        if strict:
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


def approve_refusal(arguments, transcript, session=''):
    """Why this `aidlc approve` may not run in the session, or None when it may."""
    skip, slug = False, ''
    for word in arguments:
        if skip:
            skip = False
        elif word in VALUE_OPTIONS:
            skip = True
        elif not word.startswith('-'):
            slug = pathlib.PurePosixPath(word.rstrip('/')).name
            break
    ask = (f'ask the user "Approve {"plan" if "--plan" in arguments else "spec"} {slug or "<slug>"} as written?" '
           f'(AskUserQuestion, option "Approve ...") or to type /aegisops-harness:approve {slug or "<slug>"}' + (' --plan' if '--plan' in arguments else ''))
    commands = typed_commands(transcript or '')
    if '--delegated' in arguments:
        work = [args for name, args in commands if name in WORK]
        if not work:
            return ('approve-guard: `--delegated` records that the request handed the decisions over, and this session '
                    f'shows no work command to read that from. Present the spec and {ask}.')
        if not DELEGATED.search(work[-1]):
            return ('approve-guard: `--delegated` records that the request handed the decisions over, and the request '
                    f'that started this work did not hand the decisions over. Present it and {ask}.')
        return None
    latest = commands[-1] if commands else None
    if latest and latest[0] == 'approve' and slug and slug in re.split(r'[\s/]+', latest[1].strip()) \
            and ('--plan' in arguments) == ('--plan' in latest[1].split()):
        return None
    if slug and answered_approval(transcript, slug, '--plan' in arguments, session):
        return None
    return (f'approve-guard: an approval is the user\'s act. Present the {"plan" if "--plan" in arguments else "spec"}, '
            f'then {ask} (typed by them it lets this through; they can also run `aidlc approve` in their own terminal). '
            'If the request delegated every decision, record that instead with `--delegated`.')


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


def codex_refusal(payload, calls):
    if payload.get('hook_event_name') != 'PreToolUse':
        return 'approve-guard: invalid Codex event'
    spec = importlib.util.spec_from_file_location('codex_approval', HERE / 'codex-approval.py')
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    code, reason = verifier.consume(payload, os.environ.get('PLUGIN_DATA'), calls)
    if code != 0:
        return reason or 'approve-guard: missing Codex approval'
    return None


def main():
    codex = sys.argv[1:] == ['--codex']
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 2 if codex else 0
    if not isinstance(payload, dict):
        return 2 if codex else 0
    if payload.get('tool_name') == 'Skill':
        name = str((payload.get('tool_input') or {}).get('skill', '')).strip().lower()
        if name.split(':')[-1] == 'approve' and os.environ.get('AEGISOPS_HARNESS_APPROVE_GUARD', '').lower() != 'off':
            return deny(['approve-guard: a person\'s sign-off is typed or answered by the user, never invoked by the model. '
                         'Ask the user to answer "Approve spec|plan <slug> as written?" or to type '
                         '/aegisops-harness:approve <slug> [--plan].'])
        return 0
    if payload.get('tool_name') == 'Bash':
        command = str((payload.get('tool_input') or {}).get('command', ''))
        calls = approve_calls(command, strict=codex)
        if codex and calls:
            refusal = codex_refusal(payload, calls)
            if refusal:
                return deny([refusal])
        elif not codex and os.environ.get('AEGISOPS_HARNESS_APPROVE_GUARD', '').lower() != 'off':
            for arguments in calls:
                refusal = approve_refusal(arguments, payload.get('transcript_path'), payload.get('session_id') or '')
                if refusal:
                    return deny([refusal])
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
    except Exception:
        if sys.argv[1:] == ['--codex']:
            sys.exit(deny(['integrate-gate: cannot verify Codex policy']))
        sys.exit(0)
