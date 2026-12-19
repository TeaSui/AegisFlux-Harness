# AegisOps-Harness

> One plugin for Claude Code, Codex CLI and Qoder CLI. Each runs the same lifecycle of **specify → plan → execute → verify → integrate → learn**.

Choose the installation for your host. The 12 skills, project specs and verification engine share a single source. [DeepSeek](DEEPSEEK.md) is an optional model provider for Claude Code and Codex CLI.

| Host | Install | Start a workflow | Project rules |
|---|---|---|---|
| Claude Code | [Marketplace or local checkout](#-install) | `/aegisops-harness:aidlc` | `.claude/rules/` |
| Codex CLI | [Build the Codex marketplace](CODEX.md) | `$aidlc` | Managed section in `AGENTS.md` |
| Qoder CLI | [Build the Qoder marketplace](QODER.md) | `/aegisops-harness:aidlc` | `.qoder/rules/` |

[How it works (one page)](HOW-IT-WORKS.md) · [Authoring formats](CONTRIBUTING.md#authoring-formats) · [Changelog](CHANGELOG.md) (the version is in `plugins/aegisops-harness/.claude-plugin/plugin.json`) · MIT

The following walkthrough uses Claude Code commands. A workflow starts when you run one of its commands. The skills are model-invocable (their one-line descriptions are in every session): `aidlc` invokes each stage with the Skill tool, the stage skills say they run only when you asked for that stage or `aidlc` runs it, and the two docs commands stay user-started. Every stage ends at an `aidlc` gate. The hooks are on in every session: the secret scan, the spec guard and the integrate gate with the approve guard.

**What enforces what.** Prompts advise. Hooks and local gates are a guard rail for the default path: they read files the session itself can write. Enforcement is `aidlc ci` as a required status check on a protected branch: it re-runs the pinned suite on the pull request head and trusts no stored log. See [Enforce it in CI](#-enforce-it-in-ci).

---

## 🚀 Install

### Claude Code from the marketplace

```text
/plugin marketplace add TeaSui/aegisops-harness
/plugin install aegisops-harness@AegisOps-Harness
```

### Claude Code from a local clone

```bash
claude --plugin-dir /path/to/aegisops-harness/plugins/aegisops-harness
```

### Qoder CLI

[Install the generated Qoder marketplace](QODER.md) to load the same skills with native Qoder hooks and the inherited reviewer model. The package uses Qoder's own manifest and preserves team instructions in `AGENTS.md`.

### DeepSeek

[Run Claude Code or Codex CLI with DeepSeek](DEEPSEEK.md) for a single session. Choose Flash or V4 Pro for the writer and reviewer independently. The host still runs the same skills, hooks and AIDLC gates.

### Codex

See [CODEX.md](CODEX.md) for the repo-scoped marketplace install, hook trust review, `AGENTS.md` setup, and migration steps. Codex skills are generated from the same 12 canonical skill sources; run `python3 plugins/aegisops-harness/scripts/build_codex_skills.py --check` to verify the projection.

### Updating

Releases are driven by `version` in `plugins/aegisops-harness/.claude-plugin/plugin.json`; pushing commits without bumping it does not reach installed users. Third-party marketplaces do not auto-update by default:

```text
/plugin marketplace update AegisOps-Harness
/reload-plugins
```

### Requirements

| Tool | Used by |
|---|---|
| `python3` | All hooks and `scripts/` |
| [`gitleaks`](https://github.com/gitleaks/gitleaks) | Secret gate on `git commit` / `git push` (fails closed when missing) |
| `gh` (GitHub) or Bitbucket Cloud credentials | Opening, checking and merging PRs (`scripts/pr.py`), the integrate gate |
| `.claude/rules/` in the target repository | The project's rules, in Claude Code's own folder (`aidlc rules init` writes `conventions.md`, `incidents.md`, `do-not-review.md` and a copy of each plugin rule as `aegisops-<name>.md`; never overwrites; `aidlc rules sync` refreshes the copies). Claude Code loads them into every session; `spec`, `plan`, `build` and the reviewer hold the work to them. Write each rule as a lesson (what, why, what instead). `CLAUDE.md` is Claude Code's own `/init`. |
| `.aidlc.json` in the target repository | Pins the verify command the gates trust (`aidlc config init`, `--stack java|node|go|rust|php|python` for a starting point, with `--lint`, `--secrets` and `--mutation` naming the guardrails the command runs); without it `aidlc verify` stops |
| `ruby` (optional) | Full YAML parsing in `tools/check-setup.py` (when PyYAML is absent) |

### Bitbucket Cloud

`scripts/pr.py` picks Bitbucket when `origin` is on `bitbucket.org` (SSH or HTTPS). Pushing uses your git credentials, as today. The API calls (create, checks, merge) read these from the environment, for example in `~/.claude/settings.json` under `env` or your shell profile:

| Variable | Value |
|---|---|
| `BITBUCKET_EMAIL` + `BITBUCKET_API_TOKEN` | your Atlassian account email and an [API token](https://support.atlassian.com/bitbucket-cloud/docs/using-api-tokens/) with the scopes `read:repository:bitbucket`, `read:pullrequest:bitbucket`, `write:pullrequest:bitbucket` |
| or `BITBUCKET_ACCESS_TOKEN` | a repository, project or workspace access token (sent as Bearer) |

Check with `python3 <plugin>/scripts/pr.py auth` in the repository: exit 0 means PRs can be opened. CI status comes from the build statuses your CI posts to the PR (Bitbucket Pipelines, Jenkins, CodeBuild…).

---

## ⌨️ Which command, when

| Situation | Command |
|---|---|
| New backend feature or behaviour change (request or pasted spec) | `/aegisops-harness:aidlc <request or spec>` |
| Approve a spec, or its plan (the two human gates) | `/aegisops-harness:approve <slug>` · `/aegisops-harness:approve <slug> --plan` |
| One stage at a time | `/aegisops-harness:specify` · `plan` · `execute` · `verify` · `integrate` · `learn` |
| Where is every spec, and what next | `/aegisops-harness:aidlc` (no argument) |
| Resume after `/clear` or a new session | `/aegisops-harness:aidlc <slug>` (reads `aidlc status`, `tasks.md` and `git log`) |
| After the merge: living docs, traceability and the `AGENTS.md` index | `/aegisops-harness:upgrade-service-docs <service> <feature>` |
| A service has no living docs or `AGENTS.md` | `/aegisops-harness:generate-service-docs [service]` |
| Bug fix or small change, no new decision | `/aegisops-harness:fix <bug>` |

What each command loads, which gate stops it and which files it leaves: [HOW-IT-WORKS.md](HOW-IT-WORKS.md).

## The lifecycle in one screen

The six stages are the book's loop (ch. 6), one skill each, and a spec's status is where a phase leaves it:

| Book phase | Skill | Status after | Artifact | Gate |
|---|---|---|---|---|
| Specify | `/aegisops-harness:specify` | `specified` | `spec.md` | your approval |
| Plan | `plan` | `planned` | `plan.md`, `tasks.md` | your approval of the plan |
| Execute | `execute` | `executing` (tasks done) | code, one test-first task at a time | every done check ticked |
| Verify | `verify` | `verified` | `review.md` | Layer 1 (the pinned suite, a passing test per criterion) and Layer 2 (one fresh reviewer, two rounds at most) |
| Integrate | `integrate` | `integrated` | the PR, `integrate.md` | CI green, GO; then a person reads the PR and merges |
| Learn | `learn` | `learned` | `learn.md`, the spec amended, a rule | five answers, after the merge |

Verify is the book's two layers (ch. 8), kept in one stage because both must pass before integration begins; a failure goes back to Execute. The book's human review belongs to Integrate: a person reads the diff with the spec, and what they reject goes back to Specify or Plan.

The spec is the book's one-to-three-page shape (Goal, Context, Constraints, Acceptance Criteria, Non-Goals); the plan is `plan.md` (approach, trade-offs, files affected, sequencing) plus `tasks.md` (one task per agent session). The spec and plan need separate approvals (`approved_by` and `plan_approved_by`). Claude Code supports explicit delegation. Codex requires standalone `$approve <slug>` and `$approve <slug> --plan` prompts. Merge and deploy each require an explicit request. Verify is the book's two layers (ch. 8): the pinned full suite, then one reviewer (`aegisops-harness:code-reviewer`) walking a pass/fail/n.a. checklist in a fresh context, at most two rounds; you filter its findings before fixing. `advance ... verified` re-runs the suite itself (nothing stored about a past run is trusted), checks `review.md` and ticks the spec's `Verify: test` criteria it proved. In a standard Claude Code session it runs on `sonnet`: when you write the code with Sonnet too, change `model:` in `plugins/aegisops-harness/agents/code-reviewer.md` (the book's rule of thumb: review on a different model than the one that wrote the code). `pr.py create` warns over 2000 changed lines unless the PR body has a `Size:` line. Integrate ends with the PR green and a GO in `integrate.md`; after the merge, Learn answers five questions in `learn.md`, amends the spec and writes the lesson to a rule; every escaped defect becomes a regression test. State is plain files in `docs/specs/<feature>/` (README, spec.md, plan.md, tasks.md, review.md, integrate.md, learn.md), so a fresh session resumes from them. Stop-and-ask: three failed attempts at one cause, data deletion or a migration, code that contradicts the spec, and migrations, auth, payments, infra, CI files or destructive SQL.

## 🔒 Enforce it in CI

Once per repository, by a person:

1. **Pin the verify command.** `python3 <plugin>/scripts/aidlc.py config init` reads the build and pins every kind of test (or `--cmd "<full test suite>" --junit "<report glob>"`) and writes `.aidlc.json`; an existing one is never edited by the agent. Keep the reports git-ignored and merge the file to the default branch: the gates read it from there, so a branch cannot swap its own exam.
2. **Run the gate on pull requests.** After your own toolchain setup:
   ```yaml
   - uses: actions/checkout@v4
     with:
       ref: ${{ github.event.pull_request.head.sha }}
       fetch-depth: 0
   - uses: TeaSui/aegiflux-actions/.github/actions/aidlc-gate@fee92c529a61e615cd26d1ba5bb4757ab36cbee4  # pin the trust anchor by SHA
   ```
   The distribution SHA is the unchanged gate and engine from Harness `1237d565`. The [distribution smoke run](https://github.com/TeaSui/aegiflux-actions/actions/runs/49495778508) verifies the new reference on GitHub Actions. Do not treat this as a URL-only upgrade: this pin requires `verify.tiers.fast`, whereas v9.4.1 reads flat `verify.cmd` and `verify.junit`, even though both use schema 1. Check the caller’s current pin and trusted base-branch configuration, then run its normal required PR gate before relying on the new reference. For a flat config, retain the old pin until an equivalent Action build or a separately reviewed config migration is available. Do not weaken branch protection or change verification policy. The existing Harness reference remains available during migration.

   Bitbucket Pipelines: fetch the destination branch with its history, pin the plugin to a tag, then run `aidlc ci`:
   ```yaml
   - git fetch --unshallow origin || true
   - git fetch origin "+refs/heads/$BITBUCKET_PR_DESTINATION_BRANCH:refs/remotes/origin/$BITBUCKET_PR_DESTINATION_BRANCH"
   - git clone --depth 1 --branch <tag> https://bitbucket.org/<you>/aegisops-harness.git /tmp/h
   - python3 /tmp/h/plugins/aegisops-harness/scripts/aidlc.py ci
   ```
3. **Require it.** Branch protection: the gate job as a required status check, a required review, and CODEOWNERS on `.aidlc.json`, `docs/specs/` and the scripts and workflow the gate runs. `aidlc ci` judges the specs bound to the branch; a change that unbinds a spec gets the suite only, so read the diff of `docs/specs/`.

### What `aidlc ci` does, and what it trusts

`aidlc ci` reads the base branch's `.aidlc.json`, runs the suite on the head, and evaluates every spec bound to the branch (at least `--require`, default `verified`). The job summary lists what it cannot check (who is said to have approved and reviewed, every waiver). Make it a required status check, pinned to a tag.

Trust model: prompts advise, and hooks guard the default path (a session that forgets, not one that forges). Only `aidlc ci` as a required check on a protected branch, with CODEOWNERS on `.aidlc.json`, `docs/specs/` and the scripts, enforces; the approve guard stops the model recording a human approval, but not a hand edit of the README.

## 📏 Rules, skills, hooks, agents: what goes where

Claude Code has no `rules/` component for a plugin (only a project's own `.claude/rules/`, which it loads into every session by itself). So the plugin's rules are files in `plugins/aegisops-harness/rules/`, and `aidlc rules init` copies them into the project's `.claude/rules/` as `aegisops-<name>.md`; `aidlc rules sync` refreshes the copies after a plugin update, and `aidlc init` warns when they are missing or stale. Each piece of the plugin lives where its job is:

| Kind | Holds | Here |
|---|---|---|
| `rules/` | What is always true, in any stage; short, each rule with its why and what to do instead (4 KB budget) | authority, evidence, execution, spec-integrity, stop-and-ask |
| `skills/` | A procedure with steps, one stage or task; user-started ones (`disable-model-invocation`) are the former commands | the six stages, `aidlc`, `approve`, `fix`, `test-driven-development`, `generate-service-docs`, `upgrade-service-docs` |
| `hooks/` | What a script can refuse deterministically | secrets, spec guard, integrate and approve guard |
| `agents/` | A role that needs its own context | `aegisops-harness:code-reviewer` (review and readiness) |
| `references/` | Data read on demand | documentation layout, security checklist |
| `scripts/` | Code the skills run | `aidlc`, `pr.py`, ... |

A rule a hook can enforce is a hook (the spec guard); a rule only judgement can hold is a rule.

## 🤖 Agents

| Agent | Used in | Model |
|---|---|---|
| `aegisops-harness:code-reviewer` | review: the one reviewer, with a checklist (every `pass` names its evidence); plan, on delegated input: its readiness check | sonnet |

## ✅ Validating changes

```bash
python3 tools/check-setup.py                                            # manifests, frontmatter, references, map freshness, version drift
python3 -m unittest discover -s tests          # gitleaks on PATH runs the secret-gate tests too
python3 plugins/aegisops-harness/scripts/aidlc.py ci --base origin/main # this repository's own lifecycle gate (.aidlc.json)
python3 tools/map.py                                                    # regenerate HOW-IT-WORKS.md after changing skills, agents or hooks
python3 evals/descriptions/run.py              # description lint, free
```

CI runs the unit tests, `check-setup.py` and the description lint on Python 3.9 and 3.12, and on pull requests the lifecycle gate.

---

## 📄 License

MIT © [Tea Nguyen](https://github.com/TeaSui)
