"""The gate of each stage. Every gate reads files only (README frontmatter, spec.md, plan.md, tasks.md, review.md, integrate.md, learn.md);
the suite is run by `aidlc verify`, `aidlc advance SPEC verified` and `aidlc ci`, never read back from a log."""
from aidlc_lib.core import *  # noqa: F401,F403
from aidlc_lib.parsers import *  # noqa: F401,F403
from aidlc_lib.graph import *  # noqa: F401,F403
from aidlc_lib.model import *  # noqa: F401,F403


def _signed(spec, field, command):
    value = spec.meta.get(field, '')
    if not value or re.search(r'<[^>]*>', value):
        return [fail(f'{spec.label("README.md")}: {field}: is not set ({command}: a person approves, or the request '
                     'delegated it and `--delegated` says so)')]
    return []


def gate_specified(spec):
    readme, findings = spec.label('README.md'), []
    key = spec.meta.get('key', '')
    if not KEY.match(key):
        findings.append(fail(f'{readme}: key: {key!r} must be 2-6 capital letters (prefix of every requirement ID)'))
    else:
        for other in spec.repo.spec_dirs():
            if other != spec.dir and Spec(other, spec.repo).meta.get('key') == key:
                findings.append(fail(f'{readme}: key {key} is also used by {spec.repo.rel(other)}'))
    findings += spec.requirements[1]
    findings += undeclared_layers(spec, spec.config)
    findings += _security(spec)
    approval = _signed(spec, 'approved_by', f'aidlc approve {spec.slug}')
    return findings + approval


def undeclared_layers(spec, config):
    """A `Verify: test` criterion naming a layer `verify.layers` does not declare. A spec that names layers reads the
    config, so a config with failures fails with them. Nothing to check without a config."""
    named = [(req['id'], layer) for req in spec.requirements[0] or [] if req['verify'] == 'test' for layer in req['layers']]
    if not named or not config:
        return []
    if failed(config['findings']):
        return [f for f in config['findings'] if f[0] == 'FAIL']
    return [fail(f'{rid} names layer {layer}, which verify.layers does not declare')
            for rid, layer in named if layer not in config['layers']]


def _security(spec):
    waiver = NOT_APPLICABLE.match(spec.meta.get('security', ''))
    if waiver:
        return [] if waiver.group(1).strip() else [
            fail(f'{spec.label("README.md")}: security: not-applicable needs "— <reason>"')]
    text, _ = read_text(spec.dir / 'spec.md', spec.label('spec.md'))
    if text is not None and spec_security(text):
        return []
    return [fail(f'{spec.label("spec.md")}: Constraints has no security controls (a "### Security" subsection or '
                 'a "**Security**" bullet: assets, threats, numbered controls), or set README '
                 'security: not-applicable — <reason>')]


def gate_planned(spec):
    reqs = spec.requirements[0]
    tasks, problems = spec.tasks
    findings = earlier(gate_specified(spec)) + problems + _plan_doc(spec)
    findings += _signed(spec, 'plan_approved_by', f'aidlc approve {spec.slug} --plan')
    if tasks is None:
        return unique(findings + (spec.missing('tasks.md') if not problems else []))
    ids = [r['id'] for r in reqs if r['verify'] != 'none'] if reqs is not None else None
    findings += plan_findings(tasks, ids, spec.label('tasks.md'))
    config = spec.config
    usable = config and not failed(config['findings'])
    full = [config['cmd']] + ([config['slow']['cmd']] if config['slow'] else []) if usable else []
    for task in tasks if full else []:
        if task['test'] and any(same_command(task['test'], cmd) for cmd in full):
            findings.append(warn(f'{spec.label("tasks.md")}: {task["id"]} Test: runs the full suite; narrow it to '
                                 'the task\'s tests (the full suite runs once, at verify)'))
    return unique(findings)


def _plan_doc(spec):
    """plan.md with its four sections."""
    text, error = read_text(spec.dir / 'plan.md', spec.label('plan.md'))
    if text is None:
        return [fail(error)] if error else spec.missing('plan.md')
    return plan_doc_findings(text, spec.label('plan.md'))


def gate_executing(spec):
    findings, branch = [], spec.repo.branch()
    if not branch:
        findings.append(fail('not on a branch (detached HEAD or no git repository): check out a feature branch'))
    elif branch in spec.repo.default_branches():
        findings.append(fail(f'current branch {branch} is the default branch: create a feature branch'))
    recorded = spec.meta.get('branch', '')
    if recorded and branch and recorded != branch:
        findings.append(fail(f'{spec.label("README.md")}: branch: {recorded} but the current branch is {branch}'))
    return findings


def gate_verified(spec, ticking=False):
    """The book's Verify phase, both layers (ch. 8): the files show every task done with its criteria ticked, every
    `Verify: test` criterion named by a test, the pinned config valid; review.md is the one reviewer's closed checklist.
    That the suite is green is not read from here: `advance verified`, `verify` and `ci` run it."""
    findings = earlier(gate_planned(spec))
    for task in spec.tasks[0] or []:
        where = f'{spec.label("tasks.md")}:{task["line"]}'
        boxes = task.get('criteria', [])
        if not boxes:
            findings.append(fail(f'{where}: {task["id"]} has no done check (a `- [ ]` line the tests prove)'))
        elif not task['done']:
            findings.append(fail(f'{where}: {task["id"]} is not done: tick each done check once a test shows it'))
        findings += [fail(f'{spec.label("tasks.md")}:{c["line"]}: {task["id"]} acceptance criterion not ticked: '
                          f'{c["text"][:80]}') for c in task.get('criteria', []) if not c['done']]
    for req in spec.requirements[0] or []:
        if req['verify'] == 'test' and not spec.repo.tests_referencing(req['id']):
            findings.append(fail(f'{spec.label("spec.md")}:{req["line"]}: {req["id"]} (Verify: test) is not '
                                 'referenced by any test file'))
    config = spec.config
    if config is None:
        findings.append(fail(NO_CONFIG.format(name=CONFIG_NAME)))
    else:
        findings += config['findings']
    review, problems = spec.review
    if review is None:
        findings += problems or spec.missing('review.md')
    else:
        findings += problems + review_findings(review, spec.label('review.md'))
    return unique(findings + _ticked_findings(spec, ticking))


def _tested(spec):
    return [r['id'] for r in spec.requirements[0] or [] if r['verify'] == 'test']


def _ticked_findings(spec, ticking=False):
    """The engine ticks `Verify: test` criteria as `advance verified` passes (so they are unticked while that gate is
    evaluated for `advance verified`, which re-ticks them, and required once the stage is reached); check|manual ones are ticked by the main session after the
    review. A numbered-list criterion has no box and is never reported."""
    findings, open_ = [], []
    reached = not ticking and spec.stage in STAGES and STAGES.index(spec.stage) >= STAGES.index('verified')
    for req in spec.requirements[0] or []:
        if req.get('ticked') is not False:
            continue
        if req['verify'] == 'test':
            if not reached:
                continue
            findings.append(fail(f'{spec.label("spec.md")}:{req["line"]}: {req["id"]} (Verify: test) is not ticked: '
                                 f're-run `aidlc advance {spec.dir.name} verified` (the engine ticks it; do not edit the box)'))
        elif req['verify'] in ('check', 'manual'):
            open_.append(f'{req["id"]} ({req["verify"]})')
    if open_:
        findings.append(warn(f'{spec.label("spec.md")}: criteria not ticked yet: {", ".join(open_)}; tick each one you '
                             'confirmed before `aidlc advance ... verified`'))
    return findings


def _stage_at_least(spec, stage):
    current = spec.stage
    if current in STAGES and STAGES.index(current) >= STAGES.index(stage):
        return []
    return [fail(f'{spec.label("README.md")}: stage is {current}; this gate needs stage {stage}')]


def gate_integrated(spec):
    """The book's Integrate phase: the PR is ready to merge. `advance integrated` comes before the merge, which waits
    for it (hooks/integrate-gate.py)."""
    findings = _stage_at_least(spec, 'verified') + earlier(gate_verified(spec))
    found, problems = spec.integrate
    findings += problems
    if found is None:
        return unique(findings + (spec.missing('integrate.md') if not problems else []))
    label = spec.label('integrate.md')
    findings += _open_owner_decisions(spec)
    return unique(findings + integrate_findings(found, label) + _ci_findings(spec, found, label))


def gate_learned(spec):
    """The book's Learn phase, after the merge: five answers in learn.md. The earlier gates are not re-run: the PR is
    merged and its CI is gone."""
    findings = _stage_at_least(spec, 'integrated')
    answers, problems = spec.learn
    findings += problems
    if answers is None:
        return unique(findings + (spec.missing('learn.md') if not problems else []))
    findings += learn_findings(answers, spec.label('learn.md'))
    if not spec.meta.get('docs_promoted'):
        findings.append(warn(f'{spec.label("README.md")}: docs_promoted is not set: run '
                             '/aegisops-harness:upgrade-service-docs, or the service has no living docs'))
    return unique(findings)


def _open_owner_decisions(spec):
    """A review finding closed `deferred:` is the owner's call: integrating waits until its line says `resolved:`."""
    review, _ = spec.review
    if review is None:
        return []
    label = spec.label('review.md')
    return [fail(f'{label}:{item["line"]}: owner decision open for {item["id"] or "a finding"}: the line needs '
                 f'"resolved: <who decided what>" before this integrates')
            for item in review['findings']
            if not item['open'] and re.search(r'\bdeferred\s*:', item['text'], re.I)
            and not re.search(r'\bresolved\s*:', item['text'], re.I)]


def gh_checks(root, branch):
    """[(name, state)] from the PR's CI: `gh pr checks <branch>`, or Bitbucket's PR statuses (scripts/pr.py); None
    when nothing can tell (CLI or credentials missing, no checks reported)."""
    if not branch or branch.startswith('-'):
        return None
    try:
        pr = _load('aegisops_harness_pr', HERE / 'pr.py')
        if pr.provider(root)[0] == 'bitbucket':
            return pr.checks_for(root, branch)
    except Exception:
        pass
    exe = os.environ['AIDLC_GH'] if 'AIDLC_GH' in os.environ else shutil.which('gh')
    if not exe or not os.access(exe, os.X_OK):
        return None
    try:  # `--` ends gh's flags, so a branch name can never be read as an option
        result = subprocess.run([exe, 'pr', 'checks', '--', branch], cwd=root, capture_output=True, text=True,
                                timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    rows = []
    for line in result.stdout.splitlines():
        cols = line.split('\t')
        if len(cols) >= 2 and cols[1].strip().lower() in GH_STATES:
            rows.append((cols[0].strip(), cols[1].strip().lower()))
    return rows or None


def _ci_findings(spec, found, label):
    """CI is green according to the provider. A sentence in integrate.md is taken at its word only when the repository
    config waives CI, which is a person's decision on the default branch."""
    branch = spec.meta.get('branch') or spec.repo.branch()
    checks = gh_checks(spec.repo.root, branch)
    if checks is not None:
        bad = [f'{name} ({state})' for name, state in checks if state not in ('pass', 'skipping')]
        return [fail(f'CI is not green (pr.py checks {branch}): {", ".join(bad[:8])}')] if bad else []
    config = spec.config or {}
    if not config.get('ci_waiver'):
        return [fail(f'no CI result for {branch}: `pr.py checks` returned nothing (gh missing or not signed in, no PR '
                     f'yet, or no CI on this repository). The integrated gate needs a result from CI, not a line in '
                     f'{label}; a repository without CI says so in {CONFIG_NAME}: "ci": "none — <reason>"')]
    waived = warn(f'CI is waived in {config["label"]} ({config["ci_waiver"]}): the "CI:" line of {label} is taken at '
                  'its word')
    if found['ci'] is None:
        return [waived, fail(f'{label}: no "CI:" line in ## Checks')]
    if not says_green(found['ci']):
        return [waived, fail(f'{label}:{found["ci_line"]}: CI is not green: {found["ci"]}')]
    return [waived]


GATES = {'specified': gate_specified, 'planned': gate_planned, 'executing': gate_executing, 'verified': gate_verified,
         'integrated': gate_integrated, 'learned': gate_learned}


def next_stage(current):
    if current in STAGES[:-1]:
        return STAGES[STAGES.index(current) + 1]
    return None


def _check(spec, target=None, ticking=False):
    findings = list(spec.readme[2])
    target = target or next_stage(spec.stage)
    label = spec.repo.rel(spec.dir)
    if spec.dir in spec.repo.ignored_spec_dirs:
        findings.append(fail(f'{label}: git ignores this spec folder, so it is never committed and a PR cannot reach '
                             f'it; run `git add -f {label}` (see `git check-ignore -v {label}/README.md`)'))
    if target is None:
        return findings + [('OK', f'{label}: {spec.stage} has no next stage')]
    if target not in GATES:
        return findings + [fail(f'no gate for stage {target!r} (gates: {", ".join(GATES)})')]
    try:
        findings += GATES[target](spec, ticking=True) if ticking and target == 'verified' else GATES[target](spec)
    except Exception as err:  # a gate bug must be a finding, never a traceback
        findings.append(fail(f'{label}: gate {target} could not run ({err.__class__.__name__}: {err})'))
    if not failed(findings):
        findings.append(('OK', f'{label}: gate {target} passes'))
    return findings


__all__ = [name for name in dir() if not name.startswith('__')]  # private names too: the layers above use them
