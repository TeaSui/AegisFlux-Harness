"""One function per CLI command."""
from aidlc_lib.core import *  # noqa: F401,F403
from aidlc_lib.parsers import *  # noqa: F401,F403
from aidlc_lib.graph import *  # noqa: F401,F403
from aidlc_lib.model import *  # noqa: F401,F403
from aidlc_lib.gates import *  # noqa: F401,F403
from aidlc_lib.api import *  # noqa: F401,F403
from aidlc_lib import detect, install


def quoted(text):
    return json.dumps(' '.join(str(text).split()), ensure_ascii=False)


def run_command(cmd, cwd, timeout, env=None):
    """(exit code, last ~2KB of combined output); 124 on timeout. Nothing is streamed. `env` adds variables."""
    timed_out = False
    with tempfile.TemporaryFile() as out:
        try:
            proc = subprocess.Popen(cmd, shell=True, cwd=str(cwd), stdin=subprocess.DEVNULL, stdout=out,
                                    stderr=subprocess.STDOUT, start_new_session=os.name == 'posix',
                                    env=dict(os.environ, **env) if env else None)
        except OSError as err:
            return 127, str(err)
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out, code = True, 124
            _kill_tree(proc)
        except BaseException:  # Ctrl-C, SIGTERM: do not leave the suite running behind us
            _kill_tree(proc)
            raise
        size = out.seek(0, 2)
        out.seek(max(0, size - TAIL_BYTES))
        tail = out.read().decode('utf-8', 'replace')
    return code, tail + (f'\n[aidlc: timed out after {timeout}s]' if timed_out else '')


def _kill_tree(proc):
    """Kill the shell and its children (process group on POSIX; the shell alone elsewhere)."""
    killpg, sigkill = getattr(os, 'killpg', None), getattr(signal, 'SIGKILL', None)
    try:
        if killpg and sigkill:
            killpg(proc.pid, sigkill)
        else:
            proc.kill()
    except OSError:
        proc.kill()
    proc.wait()


def parse_junit(paths, req_ids, repo, layers=None):
    """(summary, findings): summary {passed, failed, req_pass, req_fail, req_layers, unreadable}. `layers` maps a layer
    name to a regex; a test is of that layer when it matches the report's path or the test's class name."""
    layer_patterns = {name: re.compile(pattern) for name, pattern in (layers or {}).items()}
    patterns = {rid: id_pattern(rid) for rid in req_ids}
    summary = {'passed': 0, 'failed': 0, 'cases': 0, 'req_pass': set(), 'req_fail': set(), 'req_tests': {},
               'req_layers': {},
               'unreadable': False}
    findings = []
    for path in paths:
        try:
            root = ET.parse(str(path)).getroot()
        except ET.ParseError as err:
            summary['unreadable'] = True
            findings.append(fail(f'{repo.rel(path)}:{err.position[0]}: JUnit XML does not parse ({err})'))
            continue
        except OSError as err:
            summary['unreadable'] = True
            findings.append(fail(f'{repo.rel(path)}: unreadable ({err.strerror or err})'))
            continue
        for case in root.iter('testcase'):
            summary['cases'] += 1
            bad = case.find('failure') is not None or case.find('error') is not None
            skipped = case.find('skipped') is not None
            summary['failed' if bad else 'passed'] += 0 if skipped and not bad else 1
            name = f'{case.get("classname", "")} {case.get("name", "")}'
            for rid, pattern in patterns.items():
                if pattern.search(name) and not (skipped and not bad):
                    summary['req_fail' if bad else 'req_pass'].add(rid)
                    if not bad:
                        summary['req_tests'][rid] = summary['req_tests'].get(rid, 0) + 1
                        where = f'{repo.rel(path)} {case.get("classname", "")}'
                        for layer, layer_pattern in layer_patterns.items():
                            if layer_pattern.search(where):
                                counts = summary['req_layers'].setdefault(rid, {})
                                counts[layer] = counts.get(layer, 0) + 1
    summary['req_pass'] = sorted(summary['req_pass'] - summary['req_fail'])
    summary['req_fail'] = sorted(summary['req_fail'])
    return summary, findings


def cmd_next(args):
    spec = spec_arg(args)
    tasks, findings = spec.tasks
    if not tasks or failed(findings):
        findings = findings or (spec.missing('tasks.md') if tasks is None
                                else plan_findings([], None, spec.label('tasks.md')))
        return finding_result(findings, {'spec': spec.repo.rel(spec.dir), 'ready': []})
    ready = ready_tasks(tasks)
    lines = [f'{t["id"]}: {t["title"]}' for t in ready]
    if not ready:
        lines = ['all tasks are done'] if all(t['done'] for t in tasks) else ['no task is ready (open dependencies)']
    return 0, {'spec': spec.repo.rel(spec.dir), 'ready': [t['id'] for t in ready]}, lines


def _clear_reports(config):
    """Delete the old JUnit reports before a run: a build tool that finds its outputs unchanged (Gradle's UP-TO-DATE or
    FROM-CACHE) writes no new report, and the run could not be tied to a test. Only git-ignored reports (build output) are deleted."""
    if not config['junit']:
        return
    found = [p for p in globlib.glob(os.path.join(str(config['dir']), config['junit']), recursive=True)
             if os.path.isfile(p) and not os.path.islink(p)]
    try:  # only what git ignores: a tracked report is code
        listed = subprocess.run(['git', 'check-ignore', '-z', '--stdin'], cwd=config['dir'], capture_output=True, text=True,
                                input='\0'.join(found), timeout=60).stdout.split('\0') if found else []
    except (OSError, subprocess.SubprocessError):
        return
    for path in set(listed) & set(found):
        try:
            os.unlink(path)
        except OSError:
            pass


def pinned_config(spec, args):
    """The usable config of a spec, or raise UsageError; (None, result) when the config itself has failures."""
    config = spec.config
    if config is None:
        raise UsageError(NO_CONFIG.format(name=CONFIG_NAME))
    if failed(config['findings']):
        return None, finding_result(config['findings'], {'spec': spec.repo.rel(spec.dir), 'command_exit': None})
    return config, None


def _ci_base(args):
    if args.base:
        return args.base
    for name in ('GITHUB_BASE_REF', 'BITBUCKET_PR_DESTINATION_BRANCH'):
        if os.environ.get(name):
            return 'origin/' + os.environ[name]
    return None


def _guardrail_waivers(config):
    waived = [(name, WAIVER.match(value)) for name, value in (config.get('guardrails') or {}).items()]
    return [f'{GUARDRAIL_LABELS[name]} is waived ({m.group(1).strip()})' for name, m in waived if m and name in GUARDRAIL_LABELS]


def _waivers(config):
    lines = []
    if config['source'] == 'onboarding':
        lines.append(f'ONBOARDING: the verify command comes from this change ({config["label"]} is not on '
                     f'{config["ref"] or "the default branch"} yet): read that file before approving')
    if config.get('junit_waiver'):
        lines.append(f'JUnit is waived ({config["junit_waiver"]}): criteria are traced by a text search, not by a test '
                     'that ran')
    if (config.get('slow') or {}).get('junit_waiver'):
        lines.append(f'the slow tier writes no JUnit report ({config["slow"]["junit_waiver"]}): only its exit code is read')
    lines += _guardrail_waivers(config)
    if config.get('ci_waiver'):
        lines.append(f'CI is waived ({config["ci_waiver"]})')
    return lines


def _ci_summary(head, branch, trusted, rows, findings):
    bound = any(row['stage'] != '-' for row in rows)
    ran = ('The suite was run by this job; nothing was taken from a stored log.' if bound else
           'No spec is bound to this branch. Only the pinned suite was run by this job (no stage required); '
           'nothing was taken from a stored log.')
    lines = [f'## Lifecycle gate: {"FAIL" if failed(findings) else "PASS"}', '',
             f'Head `{head}` ({branch or "detached"}) against `{trusted}`. {ran}', '']
    for row in rows:
        lines.append(f'- **{row["name"]}**, stage `{row["stage"]}`, verify command {row["config"] or "(none)"}')
    claims = [(row['name'], claim) for row in rows for claim in row['claims']]
    if claims:
        lines += ['', '### Not checked by this job (read it)', ''] + [f'- {name}: {claim}' for name, claim in claims]
    shown = [(level, message) for level, message in findings if level != 'OK']
    if shown:
        lines += ['', '### Findings', ''] + [f'- **{level}** {message.splitlines()[0]}' for level, message in shown]
    return lines


class Unbound:
    """What `aidlc ci` runs the pinned suite for when no spec is bound to the branch (a fix, a chore)."""

    def __init__(self, repo):
        self.repo, self.dir, self.requirements = repo, repo.root, ([], [])


def _junit_results(pattern, started, spec, repo, folder=None, layers=None):
    """(summary or None, findings). Reports older than the run (1 s clock slack) are ignored."""
    paths = sorted(p for p in globlib.glob(os.path.join(str(folder or repo.root), pattern), recursive=True)
                   if os.path.isfile(p))
    fresh = [p for p in paths if os.path.getmtime(p) >= started - 1]
    findings = [warn(f'ignored {len(paths) - len(fresh)} JUnit file(s) older than this run')] if len(fresh) < len(paths) else []
    if not fresh:
        return None, findings + [fail(f'the JUnit glob {pattern} matches no report written by this run')]
    junit, problems = parse_junit(fresh, [r['id'] for r in spec.requirements[0] or []], repo, layers)
    findings += problems
    if junit['unreadable']:
        return junit, findings
    if not junit['cases']:
        return junit, findings + [fail(f'the JUnit glob {pattern}: the reports hold no test case')]
    if junit['req_fail']:
        findings.append(fail(f'requirement tests failed: {", ".join(junit["req_fail"])}'))
    return junit, findings


def _run_tier(spec, config, tier, timeout):
    """Run one tier's command once in the config's folder: (findings, code, tail, junit or None). `tier` is the config
    itself for the fast tier, its `slow` block for the slow one ({cmd, junit}); nothing is written."""
    root = spec.repo.root
    word = 'pinned' if tier is config else 'slow'
    before = Repo(root).code_changes()
    _clear_reports({'junit': tier['junit'], 'dir': config['dir']})
    started = time.time()
    code, tail = run_command(tier['cmd'], config['dir'], timeout)
    repo = Repo(root)
    findings, junit = [], None
    if code != 0:
        findings.append(fail(f'the {word} command exited {code}\n{tail}'))
    if before != repo.code_changes():  # the tests did not run against one version of the code: not green
        findings.append(fail(f'the {word} test command changed code files during the run (reports and build output '
                             'belong in git-ignored paths); fix that and re-run'))
    if tier['junit']:
        junit, problems = _junit_results(tier['junit'], started, spec, repo, config['dir'], config['layers'])
        findings += problems
        if code == 0 and junit and junit.get('failed'):
            findings.append(fail(f'the JUnit results hold {junit["failed"]} failed test(s) although the {word} command '
                                 'exited 0 (a runner that ignores failures is not a green suite)'))
    return findings, code, tail, junit


def _merge_junit(first, second):
    """One summary from the two tiers' reports: counts add up, a criterion failed in either tier is failed."""
    if not isinstance(first, dict) or not isinstance(second, dict):
        return first if second is None else second
    merged = {'passed': first['passed'] + second['passed'], 'failed': first['failed'] + second['failed'],
              'cases': first['cases'] + second['cases'], 'unreadable': first['unreadable'] or second['unreadable'],
              'req_fail': sorted(set(first['req_fail']) | set(second['req_fail'])), 'req_tests': dict(first['req_tests']),
              'req_layers': {rid: dict(counts) for rid, counts in first['req_layers'].items()}}
    for rid, n in second['req_tests'].items():
        merged['req_tests'][rid] = merged['req_tests'].get(rid, 0) + n
    for rid, counts in second['req_layers'].items():
        into = merged['req_layers'].setdefault(rid, {})
        for layer, n in counts.items():
            into[layer] = into.get(layer, 0) + n
    merged['req_pass'] = sorted((set(first['req_pass']) | set(second['req_pass'])) - set(merged['req_fail']))
    return merged


def run_pinned(spec, config, timeout):
    """Run the pinned verify command once in the config's folder, then (only when it came out green) the slow tier's:
    (findings, payload). Nothing is written."""
    findings, code, tail, junit = _run_tier(spec, config, config, timeout)
    payload = {'spec': spec.repo.rel(spec.dir), 'pinned_command': config['cmd'], 'pinned': config['source'],
               'command_exit': code, 'junit': junit, 'output_tail': tail}
    slow = config.get('slow')
    if slow:
        payload.update(slow_command=slow['cmd'], slow_exit=None)
        if failed(findings):
            findings.append(warn('slow tier not run: the fast tier failed, so its costly tests would prove nothing yet'))
        else:
            extra, payload['slow_exit'], slow_tail, slow_junit = _run_tier(spec, config, slow, timeout)
            findings += extra
            payload.update(junit=_merge_junit(junit, slow_junit), output_tail=slow_tail if payload['slow_exit'] else tail)
    return findings, payload


def run_verification(spec, config, timeout):
    """The proof, computed now: the pinned suite once, then every `Verify: test` criterion must have a passing test
    in the JUnit reports. (findings, payload)."""
    notes = [f for f in config['findings'] if f[0] == 'WARN']
    notes += [warn(line) for line in _guardrail_waivers(config)]
    findings, payload = run_pinned(spec, config, timeout)
    findings = notes + findings
    junit = payload['junit']
    if isinstance(junit, dict) and not junit.get('unreadable'):
        findings += [fail(f'{rid} has no passing test in the JUnit results (skipped or absent)')
                     for rid in _tested(spec) if rid not in junit['req_pass'] and rid not in junit['req_fail']]
    elif config.get('junit_waiver') and _tested(spec):
        findings.append(warn(f'traceability is static (test files name the story IDs; no test is known to have run for '
                             f'them). JUnit is waived in {config["label"]}: {config["junit_waiver"]}'))
    return findings + undeclared_layers(spec, config) + _layer_findings(spec, config, junit), payload


def _layer_findings(spec, config, junit):
    """Each layer a `Verify: test` criterion names needs a passing test of that layer."""
    findings = []
    proven = isinstance(junit, dict) and not junit.get('unreadable')
    for req in spec.requirements[0] or []:
        if req['verify'] != 'test':
            continue
        if req['layers'] and config.get('junit_waiver'):
            findings.append(fail(f'{req["id"]} names layers, which cannot be proved without JUnit (waived: {config["junit_waiver"]})'))
            continue
        for layer in req['layers']:
            if layer in config['layers'] and proven and req['id'] in junit['req_pass'] and not junit['req_layers'].get(req['id'], {}).get(layer):
                findings.append(fail(f'{req["id"]} has no passing test in layer {layer}'))
    return findings


def cmd_verify(args):
    """Run the proof now (the pinned suite once, JUnit per criterion) and print it. Writes nothing."""
    spec = spec_arg(args)
    config, refused = pinned_config(spec, args)
    if refused:
        return refused
    findings, payload = run_verification(spec, config, args.timeout)
    ok = [('OK', f'verify: the pinned command exited {payload["command_exit"]}')] if not failed(findings) else []
    return finding_result(findings + ok + _criteria_table(spec, payload['junit']), payload)


def _criteria_table(spec, junit):
    """One line per `Verify: test` criterion with the tests that passed for it, then the run's totals: the reader
    needs no JUnit XML to see what the suite proved."""
    if not isinstance(junit, dict) or junit.get('unreadable'):
        return []
    lines = [('OK' if junit['req_tests'].get(rid) else 'WARN',
              f'{rid}: {junit["req_tests"].get(rid, 0)} passing tests{_by_layer(junit["req_layers"].get(rid))}')
             for rid in _tested(spec)]
    return lines + [('WARN' if junit['failed'] else 'OK', f'{junit["passed"] + junit["failed"]} tests ran, {junit["failed"]} failed')]


def _by_layer(counts):
    return f' ({", ".join(f"{name} {n}" for name, n in sorted(counts.items()))})' if counts else ''


def cmd_status(args):
    root = repo_arg(args)
    items = status(root)
    lines = []
    for item in items:
        state = {True: 'PASS', False: 'BLOCKED', None: ''}[item['passes']]
        lines.append(f'{item["path"]}  {item["stage"]} → {item["next"] or "-"}  {state}')
        lines += [f'    {b}' for b in item['blockers'][:3]]
    return 0, {'repo': str(root), 'specs': items}, lines or ['no specs under docs/specs/ or */docs/specs/']


def cmd_check(args):
    spec = spec_arg(args)
    findings = _check(spec, args.to)
    return finding_result(findings, {'spec': spec.repo.rel(spec.dir), 'stage': spec.stage,
                                     'target': args.to or next_stage(spec.stage)})


def cmd_advance(args):
    spec = spec_arg(args)
    with spec_lock(spec.dir):
        return _advance(spec, args.stage, args)


def _advance(spec, target, args):
    current = spec.stage
    payload = {'spec': spec.repo.rel(spec.dir), 'from': current, 'to': target, 'advanced': False}
    if current not in STAGES:
        raise UsageError(f'{spec.label("README.md")}: {stage_problem(current)}')
    if args.back:
        return _move_back(spec, current, target, args.reason, payload)
    expected = STAGES[STAGES.index(target) - 1] if target in STAGES[1:] else None
    if expected != current and not (target == 'verified' and current == 'verified'):  # verified re-runs: re-prove, re-tick
        raise UsageError(f'{current} cannot advance to {target} (next: {next_stage(current) or "none"}; '
                         'use --back --reason to move backwards)')
    findings = [] if spec.key else [fail(f'{spec.label("README.md")}: no valid key: — add "key: <2-6 capitals>" '
                                         '(unique per repository) before advancing')]
    findings += _check(spec, target, ticking=target == 'verified')
    if target == 'verified' and not failed(findings):  # stateless: the suite runs now, nothing stored is trusted
        config, refused = pinned_config(spec, args)
        if refused:
            return refused
        proof, payload_run = run_verification(spec, config, args.timeout)
        findings = [f for f in findings if f[0] != 'OK'] + proof
        payload['command_exit'] = payload_run['command_exit']
        proven = payload_run['junit']['req_pass'] if isinstance(payload_run['junit'], dict) else None
    if failed(findings):
        return finding_result(findings, payload)
    updates = {'status': target, 'updated': today()}
    if target == 'executing':
        updates['branch'] = spec.repo.branch()
    set_frontmatter(spec.dir / 'README.md', updates)
    if target == 'verified':
        _set_boxes(spec, True, proven)
    payload.update(advanced=True)
    return finding_result(findings + [('OK', f'{payload["spec"]}: {current} → {target}')], payload)


def _set_boxes(spec, tick, proven=None):
    """Tick (`- [ ]` to `- [x]`) the `Verify: test` criteria with a passing test (`proven`; None when JUnit is waived:
    every one the gate traced), or untick every criterion. Only the box character of those lines changes; the file is
    read and written as bytes, so line endings and all other text stay identical."""
    path = spec.dir / 'spec.md'
    lines = path.read_bytes().split(b'\n')
    lines_by_no = {r['line']: r for r in spec.requirements[0] or []}
    changed = False
    for no, req in lines_by_no.items():
        if req.get('ticked') is None or no > len(lines):
            continue
        if tick and (req['ticked'] or req['verify'] != 'test' or (proven is not None and req['id'] not in proven)):
            continue
        if not tick and not req['ticked']:
            continue
        new = re.sub(rb'^([-*+]\s+\[)[ ](\])' if tick else rb'^([-*+]\s+\[)[xX](\])',
                     rb'\g<1>' + (b'x' if tick else b' ') + rb'\g<2>', lines[no - 1], count=1)
        changed = changed or new != lines[no - 1]
        lines[no - 1] = new
    if changed:
        path.write_bytes(b'\n'.join(lines))


def _move_back(spec, current, target, reason, payload):
    if not reason:
        raise UsageError('--back needs --reason')
    if current not in STAGES or target not in STAGES or STAGES.index(target) >= STAGES.index(current):
        raise UsageError(f'--back moves to an earlier stage than {current}')
    updates = {'status': target, 'updated': today()}
    if STAGES.index(target) <= STAGES.index('specified'):
        updates['plan_approved_by'] = ''  # the plan is reworked: it needs its own approval again
    if target == 'proposed':
        updates['approved_by'] = ''  # a spec sent back to proposed needs a fresh approval
    set_frontmatter(spec.dir / 'README.md', updates)
    if STAGES.index(target) <= STAGES.index('executing'):
        _set_boxes(spec, False)
    payload.update(advanced=True, reason=reason)
    return 0, payload, [f'OK {payload["spec"]}: {current} → {target} (back: {reason})']


def cmd_approve(args):
    """Record who approved the spec (or, with --plan, the plan) in the README. A person's act: hooks/integrate-gate.py
    refuses it to the model unless the user typed it or the request delegated the decisions."""
    spec = spec_arg(args)
    name = 'plan.md' if args.plan else 'spec.md'
    if not (spec.dir / name).is_file():
        raise UsageError(f'{spec.label(name)} does not exist: nothing to approve')
    by = args.by
    if not by:
        user = spec.repo.git('config', 'user.name')
        by = user.stdout.strip() if user is not None and user.returncode == 0 else ''
    by = ' '.join(str(by or '').split())
    if not by:
        raise UsageError('pass --by "<name>" (git user.name is not set)')
    field = 'plan_approved_by' if args.plan else 'approved_by'
    stamp = f'{by} (delegated in request)' if args.delegated else f'{by} ({today()})'
    with spec_lock(spec.dir):
        set_frontmatter(spec.dir / 'README.md', {field: stamp})
    return 0, {'spec': spec.repo.rel(spec.dir), field: stamp}, [f'OK {field}: {stamp}']


def _claims(spec, config):
    """What CI cannot check and a person should read: who is said to have approved, the review verdict, every waiver."""
    lines = [f'approved_by: {spec.meta.get("approved_by") or "(not set)"}; '
             f'plan_approved_by: {spec.meta.get("plan_approved_by") or "(not set)"}']
    review = spec.review[0]
    if review:
        lines.append(f'review verdict: {review["verdict"] or "(none)"}')
    return lines + _waivers(config)


CI_GATE = {'specified': 'specified', 'planned': 'planned', 'executing': 'planned', 'verified': 'verified',
           'integrated': 'verified', 'learned': 'verified'}  # `integrated` itself waits for this check's result


def cmd_ci(args):
    """Recompute the evidence on the checked-out head with the config of the base ref. Reads nothing from a log and
    writes nothing to a spec folder."""
    root = repo_arg(args)
    base = _ci_base(args)
    repo = Repo(root, base=base)
    trusted = repo.trusted_ref
    if trusted is None:
        what = f'--base {base} is not a commit in this checkout' if base else 'no base ref found'
        raise UsageError(f'{what}: fetch the base branch with its history (actions/checkout fetch-depth: 0, or '
                         '`git fetch origin <branch>`) and pass --base origin/<branch>')
    branch = args.branch or os.environ.get('GITHUB_HEAD_REF') or os.environ.get('BITBUCKET_BRANCH') or repo.branch()
    head = repo.git('rev-parse', 'HEAD')
    head = head.stdout.strip()[:12] if head is not None and head.returncode == 0 else '?'
    specs = [spec for spec in (Spec(folder, repo) for folder in repo.spec_dirs())
             if branch and spec.meta.get('branch') == branch]
    findings, rows = [], []
    if repo.code_dirty:
        findings.append(fail('the checkout has uncommitted code: this check judges a commit'))
    for spec in specs or [Unbound(repo)]:
        bound = isinstance(spec, Spec)
        name = repo.rel(spec.dir) if bound else f'(no spec bound to {branch or "this checkout"})'
        config = spec.config if bound else load_config(repo, [root])
        row = {'name': name, 'stage': spec.stage if bound else '-', 'config': None, 'claims': []}
        rows.append(row)
        if bound and spec.stage not in STAGES:
            findings.append(fail(f'{name}: {stage_problem(spec.stage)}'))
            continue
        if config is None:
            findings.append(fail(NO_CONFIG.format(name=CONFIG_NAME)))
            continue
        findings += config['findings']
        if failed(config['findings']):
            continue
        row.update(config=f'`{config["cmd"]}` ({config["label"]}, {config["source"]})',
                   claims=_claims(spec, config) if bound else _waivers(config))
        proof, _ = run_verification(spec, config, args.timeout)
        findings += proof
        if not bound:
            findings.append(('OK', f'no spec is bound to {branch or "this checkout"}: only the pinned suite was run'))
            continue
        if args.require != 'none' and STAGES.index(spec.stage) < STAGES.index(args.require):
            findings.append(fail(f'{name}: the spec is at {spec.stage}; this check needs it at {args.require} '
                                 '(finish the stages, commit the spec folder and push)'))
        findings += _check(spec, CI_GATE[spec.stage]) if spec.stage in CI_GATE else []
    findings = unique(findings)
    summary = _ci_summary(head, branch, trusted, rows, findings)
    target = args.summary or os.environ.get('GITHUB_STEP_SUMMARY')
    if target:
        try:
            with open(target, 'a', encoding='utf-8') as handle:
                handle.write('\n'.join(summary) + '\n')
        except OSError:
            pass
    return finding_result(findings, {'base': trusted, 'branch': branch, 'head': head,
                                     'specs': [row['name'] for row in rows], 'summary': summary})


CONFIG_SKELETON = {'schema': SCHEMA, 'verify': {'tiers': {'fast': {'cmd': '', 'junit': ''}}}}


# `config init --stack`: a starting point per stack, never a verdict. The fast tier runs lint, tests with a JUnit report and a
# secrets scan; the slow tier runs mutation testing (never in execute: only `verify` runs it, after the fast tier is green).
# A mutation tool writes no JUnit report, so its slow tier is judged by its exit code. An explicit flag beats the preset.
MUTATION_JUNIT = 'none — {tool} judges by its exit code and writes no JUnit report'
STACKS = {
    'java': {'cmd': './gradlew spotlessCheck test && gitleaks dir .', 'slow': './gradlew pitest',
             'junit': 'build/test-results/**/*.xml', 'lint': 'spotlessCheck', 'secrets': 'gitleaks', 'mutation': 'pitest',
             'needs': 'Gradle plugins spotless and info.solidsoft.pitest; gitleaks'},
    'node': {'cmd': 'npx eslint . && npx vitest run --reporter=junit --outputFile=reports/junit.xml && gitleaks dir .',
             'slow': 'npx stryker run', 'junit': 'reports/junit.xml', 'lint': 'eslint',
             'secrets': 'gitleaks', 'mutation': 'stryker',
             'needs': 'eslint, vitest (with jest: jest-junit), @stryker-mutator/core; gitleaks (Next.js and plain Node)'},
    'go': {'cmd': 'golangci-lint run && gotestsum --junitfile reports/junit.xml ./... && gitleaks dir .',
           'slow': 'go-mutesting ./...', 'junit': 'reports/junit.xml', 'lint': 'golangci-lint',
           'secrets': 'gitleaks', 'mutation': 'go-mutesting',
           'needs': 'golangci-lint, gotestsum, go-mutesting; gitleaks'},
    'rust': {'cmd': 'cargo clippy --all-targets -- -D warnings && cargo nextest run --profile ci && gitleaks dir .',
             'slow': 'cargo mutants', 'junit': 'target/nextest/ci/junit.xml',
             'lint': 'clippy', 'secrets': 'gitleaks', 'mutation': 'cargo mutants',
             'needs': 'cargo-nextest with a `ci` profile that writes junit.xml (.config/nextest.toml), cargo-mutants; gitleaks'},
    'php': {'cmd': 'vendor/bin/phpstan analyse && vendor/bin/phpunit --log-junit reports/junit.xml && gitleaks dir .',
            'slow': 'vendor/bin/infection', 'junit': 'reports/junit.xml',
            'lint': 'phpstan', 'secrets': 'gitleaks', 'mutation': 'infection',
            'needs': 'phpstan, phpunit, infection/infection (composer require --dev); gitleaks'},
    'python': {'cmd': 'ruff check . && pytest --junitxml=reports/junit.xml && gitleaks dir .', 'slow': 'mutmut run',
               'junit': 'reports/junit.xml', 'lint': 'ruff', 'secrets': 'gitleaks',
               'mutation': 'mutmut', 'needs': 'ruff, pytest, mutmut; gitleaks'},
}


def _auto_config(folder, args):
    """No --cmd, --junit or --stack: read the build and pin every kind of test it has. (data, notes) or raise UsageError."""
    stack = detect.stack_of(folder)
    if stack is None:
        raise UsageError('config init could not tell the stack (no build.gradle, pom.xml, package.json, go.mod, Cargo.toml, '
                         'composer.json or pyproject.toml here): pass --stack, or --cmd and --junit')
    if stack == 'java' and detect.build_file(folder)[0]:
        plan = detect.gradle_plan(folder)
        installed, problems = ([], [])
        if not args.no_install:
            installed, problems = install.ensure_tools(folder, plan)
            if problems:  # the suite must run every tool: no file is written with a waiver the install could have avoided
                raise UsageError('config init could not install what the suite needs, so it wrote nothing:\n  - ' +
                                 '\n  - '.join(problems) + '\nFix the cause (for the Gradle plugins: run `./gradlew testClasses` '
                                 'and read its error; the repository token and network must work), then run `config init` again. '
                                 '`--no-install` writes the file with those tools waived instead.')
            if installed:
                plan = detect.gradle_plan(folder)  # the command now runs what was just installed
        data = json.loads(json.dumps(CONFIG_SKELETON))
        tiers = data['verify']['tiers']
        tiers['fast'] = plan['fast']
        if plan['slow']:
            tiers['slow'] = plan['slow']
        data['verify']['layers'] = plan['layers']
        data['verify']['guardrails'] = plan['guardrails']
        suggest = [f'INSTALLED {name}' for name in installed]
        if args.no_install and plan['suggest']:
            suggest += [f'SUGGEST {hint}' for hint in plan['suggest']]
            suggest.append('SUGGEST install what is missing, then delete this uncommitted file and run `config init` '
                           'again: the file is not edited once it exists')
        return data, suggest + [f'NOTE detected Gradle test tasks: {", ".join(plan["tasks"])}; every one is run '
                      f'(fast: {plan["fast"]["cmd"].split(" && ")[0]}' +
                      (f'; slow, only when fast is green: {plan["slow"]["cmd"]}' if plan['slow'] else '') + ').']
    preset = STACKS[stack]
    for name in ('cmd', 'junit', *GUARDRAILS):
        setattr(args, name, preset[name])
    args.stack = stack
    return None, [f'NOTE detected stack {stack}: the preset is a starting point: install {preset["needs"]}.']


def cmd_config(args):
    """init: write the repository config (never overwrites). With no --cmd, --junit or --stack it reads the build and
    pins every kind of test it finds; an existing file is never touched."""
    root = repo_arg(args)
    folder = (root / args.dir).resolve() if args.dir else root
    path = folder / CONFIG_NAME
    if path.exists():
        raise UsageError(f'{path} already exists and is not changed by an agent: it is edited by a person, in its own change')
    preset = STACKS[args.stack] if args.stack else {}
    auto_notes, data = [], None
    if not (args.stack or args.cmd or args.junit):
        data, auto_notes = _auto_config(folder, args)
        preset = STACKS[args.stack] if args.stack else {}
    for name in ('cmd', 'junit', *GUARDRAILS):
        if getattr(args, name) is None and name in preset:
            setattr(args, name, preset[name])
    if data is None and (not args.cmd or not args.junit):
        raise UsageError('config init needs --cmd "<full test suite>" and --junit "<report glob>" '
                         '(or --junit "none — <reason>")')
    guardrails = {}
    if data is None:
        data = json.loads(json.dumps(CONFIG_SKELETON))
        data['verify']['tiers']['fast'].update(cmd=args.cmd, junit=args.junit)
        if preset.get('slow') and args.cmd == preset['cmd']:  # the preset's own command: its mutation step is the slow tier
            data['verify']['tiers']['slow'] = {'cmd': preset['slow'], 'junit': MUTATION_JUNIT.format(tool=preset['mutation'])}
        guardrails = {name: getattr(args, name) for name in GUARDRAILS if getattr(args, name) is not None}
        if guardrails:
            data['verify']['guardrails'] = guardrails
    else:
        guardrails = data['verify']['guardrails']
    text = json.dumps(data, indent=2, ensure_ascii=False) + '\n'
    _, findings = parse_config(text, CONFIG_NAME)
    if failed(findings):
        raise UsageError('; '.join(m for level, m in findings if level == 'FAIL'))
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    rel = Repo(root).rel(path)
    absent = [name for name in GUARDRAILS if name not in guardrails]
    notes = [f'WARN guardrails not declared: {", ".join(absent)} (--lint, --secrets, --mutation: a tool the command '
             'runs, or "none — <reason>")'] if absent else []
    notes = auto_notes + notes
    if preset and not auto_notes:  # an explicit --stack
        notes.insert(0, f'NOTE stack {args.stack} is a starting point: install {preset["needs"]}; edit the command '
                        '(scope mutation testing to what you can afford) before merging it.')
    return 0, {'path': rel, 'config': data}, [
        f'OK wrote {rel}', *notes, 'Keep the JUnit reports and build output git-ignored, protect this file '
        '(CODEOWNERS), and merge it to the default branch: until then the gates run in onboarding mode.']


README_SKELETON = """---
status: proposed
key: {key}
branch:
security: required
approved_by:
plan_approved_by:
updated: {today}
---
# {slug}

Spec: `spec.md`. Plan: `plan.md`, tasks: `tasks.md`.
"""
SPEC_SKELETON = """# SPEC: {slug}

<!-- Template: skills/specify/SKILL.md. Criterion n is requirement {key}-n; tests reference it as {key}-n.
     One to three pages. No technology choices, file paths or code except what an interface fixes. -->

## Goal
<!-- 1-2 sentences: what we build and why. -->

## Context
<!-- Short bullets about the existing system. Every assumption: `Assumption: <it> (source: <where> | no source)`. -->

## Constraints
<!-- What must not break. A trust boundary adds `### Security`: assets, threats, numbered controls. -->

## Acceptance Criteria
<!-- - [ ] {key}-1: <independently testable; name the test or check that proves it> (Verify: check — <command>)
     Risky change (money, data, security, external integration): add failure-mode, concurrency, observability, rollback. -->

## Non-Goals
<!-- What is explicitly out of scope. -->
"""


def cmd_init(args):
    if not KEY.match(args.key):
        raise UsageError(f'--key {args.key!r} must be 2-6 capital letters')
    root = repo_arg(args)
    ref = args.spec
    target = pathlib.Path(ref).resolve() if ('/' in ref or os.sep in ref) else root / 'docs' / 'specs' / ref
    if not SLUG.match(target.name):
        raise UsageError(f'{target.name!r} is not a kebab-case slug')
    if (target / 'README.md').exists():
        raise UsageError(f'{target} already has a README.md')
    repo = Repo(repo_root(target))
    for other in repo.spec_dirs():
        if Spec(other, repo).meta.get('key') == args.key:
            raise UsageError(f'key {args.key} is already used by {repo.rel(other)}')
    target.mkdir(parents=True, exist_ok=True)
    values = {'key': args.key, 'slug': target.name, 'today': today()}
    written = []
    for name, skeleton in (('README.md', README_SKELETON), ('spec.md', SPEC_SKELETON)):
        if not (target / name).exists():
            (target / name).write_text(skeleton.format(**values), encoding='utf-8')
            written.append(name)
    rel = repo.rel(target)
    lines = [f'OK created {rel}: {", ".join(written)}']
    has_folder_rules = any((repo.root / RULES_DIR).glob('*.md'))
    agents_path = repo.root / 'AGENTS.md'
    try:
        has_codex_rules = (DEFAULT_HOST != 'qoder' and agents_path.is_file()
                           and CODEX_RULES_BEGIN in agents_path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError):
        has_codex_rules = False
        lines.append('WARN cannot read optional AGENTS.md rules')
    if not has_folder_rules and not has_codex_rules:
        where = RULES_DIR + ('/' if DEFAULT_HOST == 'qoder' else '/ or managed Codex AGENTS.md section')
        lines.append(f'WARN no project rules in {where}: run `aidlc rules init`, '
                     'then write the conventions the reviewer must hold the code to')
    elif has_folder_rules:
        stale = stale_plugin_rules(repo.root)
        if stale:
            lines.append(f'WARN the plugin\'s rules in {RULES_DIR}/ are missing or out of date ({", ".join(stale)}): run '
                         '`aidlc rules sync`')
    return 0, {'path': rel, 'files': written}, lines


# A source checkout supports Claude and Codex. Each packaged adapter carries one manifest.
DEFAULT_HOST = next((host for host in ('claude', 'qoder', 'codex')
                     if (HERE.parent / f'.{host}-plugin/plugin.json').is_file()), 'claude')
RULES_DIR = f'.{DEFAULT_HOST}/rules'
RULE_SKELETONS = {
    'conventions.md': '''# Conventions

<!-- Give each rule an action, why it matters and how to apply it.
- **Give money an explicit scale.**
  - Why — Floating-point rounding can change a refund by one cent.
  - How — Use `Money.of(amount, currency)` instead of `double`.

Use `paths:` frontmatter to scope a rule to matching files. -->
''',
    'incidents.md': '''# Past incidents

<!-- One line each: what broke, and what the reviewer should flag so it does not break again.
     Example: Refund retried after a timeout paid twice -> flag any money call without an idempotency key. -->
''',
    'do-not-review.md': '''# Do not review

<!-- Paths the reviewer skips: generated code, vendored code, snapshots. One glob per line.
     Example: build/**, src/generated/**, **/*.snap -->
''',
}


PLUGIN_RULES = HERE.parent / 'rules'  # the plugin's own rules; a plugin has no rules component, so a project gets copies
RULE_PREFIX = 'aegisops-'  # the copies carry it, so `rules sync` never touches a file the team wrote


def _plugin_version():
    try:
        return json.loads((HERE.parent / f'.{DEFAULT_HOST}-plugin' / 'plugin.json').read_text(encoding='utf-8')).get('version', '?')
    except (OSError, ValueError):
        return '?'


def _plugin_rule_copies():
    """{rule file name: text}: each rule of the plugin, with a line saying where it comes from."""
    copies = {}
    for path in sorted(PLUGIN_RULES.glob('*.md')):
        title, _, body = path.read_text(encoding='utf-8').partition('\n')
        note = (f'<!-- AegisOps-Harness {_plugin_version()}: a copy of the plugin\'s rule, refreshed by `aidlc rules sync`; '
                'write your own rules in other files. -->')
        copies[RULE_PREFIX + path.name] = f'{title}\n{note}\n{body}'
    return copies


def stale_plugin_rules(root):
    """Names of the plugin's rule copies that a project lacks or that differ from the plugin's current text."""
    folder = root / RULES_DIR
    stale = []
    for name, text in _plugin_rule_copies().items():
        try:
            if (folder / name).read_text(encoding='utf-8') != text:
                stale.append(name)
        except (OSError, ValueError):  # missing, unreadable or not UTF-8: it is not the plugin's text
            stale.append(name)
    return stale


def cmd_rules(args):
    """Refresh only plugin-owned rule copies. Check linked destinations before writing any files."""
    root = repo_arg(args)
    runtime = getattr(args, 'runtime', DEFAULT_HOST)
    rules_dir = f'.{runtime}/rules'
    folder = root / rules_dir
    copies = _plugin_rule_copies()
    targets = [folder.parent, folder, *(folder / name for name in (*RULE_SKELETONS, *copies))]
    if runtime == 'codex':
        targets.append(root / 'AGENTS.md')
    for path in targets:
        if path.is_symlink() or (path.is_file() and path.stat().st_nlink > 1):
            raise UsageError(f'refusing linked rule destination {path.relative_to(root)}')
    if runtime == 'codex':
        _integrate_codex_agents(root, args.action)
    folder.mkdir(parents=True, exist_ok=True)
    written, updated = [], []
    if args.action == 'init':
        for name, text in RULE_SKELETONS.items():
            if not (folder / name).exists():
                (folder / name).write_text(text, encoding='utf-8')
                written.append(name)
    for name, text in copies.items():
        target = folder / name
        if not target.exists():
            target.write_text(text, encoding='utf-8')
            (written if args.action == 'init' else updated).append(name)
        elif args.action == 'sync':
            try:
                current = target.read_text(encoding='utf-8')
            except (OSError, ValueError):
                current = None
            if current != text:
                try:
                    target.write_text(text, encoding='utf-8')
                except OSError as err:
                    raise UsageError(f'cannot write {rules_dir}/{name}: {err.strerror or err}') from err
                updated.append(name)
    lines = [f'OK wrote {rules_dir}/: {", ".join(written)}' if written else f'OK {rules_dir}/ has every file: nothing written']
    if updated:
        lines.append(f'OK refreshed from the plugin: {", ".join(updated)}')
    if runtime == 'codex':
        lines.append('Codex loads AGENTS.md automatically. The managed section contains the full plugin rules; '
                     '`.codex/rules/` holds named copies for reference. Existing AGENTS.md text outside the managed '
                     'section is preserved. `rules sync --runtime codex` refreshes the managed section and '
                     '`.codex/rules/aegisops-*.md` copies.')
    else:
        host = 'Qoder CLI' if runtime == 'qoder' else 'Claude Code'
        lines.append(f'Commit the folder. {host} loads it into every session; `specify`, `plan`, `execute` and the reviewer '
                     'hold the work to it. Your own rules go in `conventions.md` and `incidents.md`; `aidlc rules sync` refreshes '
                     f'the `{RULE_PREFIX}` files after a plugin update.')
    return 0, {'path': rules_dir, 'files': written, 'updated': updated}, lines


CODEX_RULES_BEGIN = '<!-- BEGIN AegisOps-Harness managed Codex rules -->'
CODEX_RULES_END = '<!-- END AegisOps-Harness managed Codex rules -->'


def _codex_agents_section():
    rules = []
    for path in sorted(PLUGIN_RULES.glob('*.md')):
        # Keep rule headings nested under the managed section of AGENTS.md.
        rules.append('##' + path.read_text(encoding='utf-8').rstrip())
    return '\n\n'.join([
        CODEX_RULES_BEGIN,
        '## AegisOps-Harness Codex workflow',
        'Use the repository `AGENTS.md` as the persistent Codex instructions. Run the shared engine from the installed '
        'plugin with `python3 "$AEGISOPS_HARNESS_PLUGIN_ROOT/scripts/aidlc.py"`; the variable must point to the plugin '
        'checkout. Follow its six stages: specify, plan, execute, verify, integrate, learn. Never fabricate approvals or '
        'test evidence. A local hook is a guardrail; required protected-branch checks are the enforcement boundary.',
        *rules,
        CODEX_RULES_END,
    ])


def _codex_markers(text):
    """Only standalone markers outside Markdown examples can delimit a writable span."""
    fence = None
    for line in text.splitlines():
        if fence:
            if re.fullmatch(r' {0,3}' + fence + fence[0] + r'*\s*', line):
                fence = None
            continue
        opening = re.match(r' {0,3}(`{3,}|~{3,})', line)
        if opening:
            fence = opening[1]
        elif line in (CODEX_RULES_BEGIN, CODEX_RULES_END):
            yield line
    if fence:
        raise UsageError('AGENTS.md has an unclosed code fence. Close it before managing Codex rules.')


def _integrate_codex_agents(root, action):
    """Append or refresh only AegisOps-owned instructions; keep all repository-owned AGENTS.md text byte-for-byte."""
    path = root / 'AGENTS.md'
    try:
        current = path.read_bytes().decode('utf-8') if path.exists() else ''
    except (OSError, UnicodeError) as err:
        raise UsageError(f'cannot read AGENTS.md: {err}') from err
    section = _codex_agents_section()
    markers = list(_codex_markers(current))
    if CODEX_RULES_BEGIN in current or CODEX_RULES_END in current:
        if (markers != [CODEX_RULES_BEGIN, CODEX_RULES_END] or current.count(CODEX_RULES_BEGIN) != 1
                or current.count(CODEX_RULES_END) != 1):
            raise UsageError('AGENTS.md has incomplete or ambiguous AegisOps markers. Use one standalone pair outside examples.')
        if action == 'sync':
            start, end = current.index(CODEX_RULES_BEGIN), current.index(CODEX_RULES_END)
            updated = current[:start] + section + current[end + len(CODEX_RULES_END):]
        else:
            updated = current
    else:
        if action == 'sync' and current:
            raise UsageError('AGENTS.md has no AegisOps managed section; run `aidlc rules init --runtime codex` first')
        updated = current + ('\n\n' if current else '') + section + '\n'
    if updated != current:
        try:
            path.write_bytes(updated.encode('utf-8'))
        except OSError as err:
            raise UsageError(f'cannot write AGENTS.md: {err.strerror or err}') from err


__all__ = [name for name in dir() if not name.startswith('__')]  # private names too: the layers above use them
