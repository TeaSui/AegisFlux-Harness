# AegisOps Harness for Qoder CLI

Run a backend change through **specify → plan → execute → verify → integrate → learn**. Project files hold the state. Qoder loads the skills, reviewer and hooks from one native plugin.

[Command map](HOW-IT-WORKS.md) · [Authoring guide](CONTRIBUTING.md#authoring-formats) · [Plugin manifest](plugins/aegisops-harness/.qoder-plugin/plugin.json) · [Changelog](CHANGELOG.md) · MIT

## Install

Use [Qoder CLI](https://docs.qoder.com/cli/installation) with plugin support, Git and Python 3.9+. These examples use the `qodercli` executable from `@qoder-ai/qodercli` 1.2.1. Use `qoder` on installations where `qoder plugins --help` opens the CLI plugin manager. Review the [hook commands](plugins/aegisops-harness/hooks/hooks.json) before installation.

### Install from this branch

From a directory outside your target project, clone the Qoder branch and register the local [marketplace](.qoder-plugin/marketplace.json).

```sh
git clone --branch feat/qoder-native --single-branch https://github.com/TeaSui/aegisops-harness.git aegisops-qoder
cd aegisops-qoder
qodercli plugins validate "$PWD/plugins/aegisops-harness"
qodercli plugins marketplace add "$PWD"
qodercli plugins install aegisops-harness@aegisops-harness
qodercli plugins list --json
qodercli skills list
qodercli agents list
```

Look for `aegisops-harness:aidlc` and `aegisops-harness:code-reviewer`. Note the enabled plugin's `installPath` in the JSON output. Restart the CLI or use `/plugins reload` after installation.

For a single development session, skip the marketplace installation and run `qodercli --plugin-dir /absolute/path/to/aegisops-qoder/plugins/aegisops-harness` from the target repository. Avoid loading both copies.

### Set up each project

Run these commands at the root of the repository you want to work on. Replace the example path with `installPath` or the absolute plugin directory for a development session.

```sh
export QODER_PLUGIN_ROOT="/absolute/path/to/plugins/aegisops-harness"
python3 "$QODER_PLUGIN_ROOT/scripts/aidlc.py" rules init
python3 "$QODER_PLUGIN_ROOT/scripts/aidlc.py" status
qodercli
```

In Qoder, run `/aegisops-harness:aidlc` with no argument. An empty project has no specs yet. To begin a feature, enter `/aegisops-harness:aidlc Add CSV export for completed orders`. The [SessionStart hook](plugins/aegisops-harness/hooks/session-start.py) supplies absolute paths to the model. Qoder sets `QODER_PLUGIN_ROOT` and `QODER_PLUGIN_DATA` for plugin hooks. If that context is unavailable, verify the installed path before invoking any bundled script.

Qoder reads [project memory](https://docs.qoder.com/cli/memory) from `AGENTS.md` and `.qoder/rules/`. Commit the project rules. Initializing rules preserves existing files and leaves `AGENTS.md` alone. After an update, `rules sync` refreshes only plugin-owned `aegisops-*.md` copies. Keep team conventions and incidents in their own files.

### Approve one document at a time

Submit a standalone command after reading the document. For example, to approve the spec and later its plan, send the following commands **in separate turns**, each at its own stop.

```text
/aegisops-harness:approve csv-export
/aegisops-harness:approve csv-export --plan
```

The [prompt hook](plugins/aegisops-harness/hooks/approval.py) records one attempt for five minutes, scoped to the session, Git worktree, `git config user.name`, slug, document path and content digest. The document must exist and its slug must resolve uniquely. If it changes before the tool call, reread it and approve again. The check covers the moment of tool invocation. Another prompt in that session clears the intent. The [tool hook](plugins/aegisops-harness/hooks/integrate-gate.py) consumes it before checking the exact command. A conversational answer or delegated request cannot grant approval in Qoder.

If your client does not deliver the literal slash command to `UserPromptSubmit`, the agent must stop. The person who reviewed the document can use their own terminal to run `python3 "$QODER_PLUGIN_ROOT/scripts/aidlc.py" approve csv-export` (add `--plan` only for a plan), then resume with `/aegisops-harness:aidlc csv-export`. Check hook trust and status in Qoder. Local hooks cover matching events only. Keep CI and independent human review required on protected branches.

Rule installation and sync refuse symlinked directories, linked rule destinations and files with multiple hard links. Review the links before replacing them with regular project files.

### Update or remove

Update the local checkout, run `qodercli plugins marketplace update aegisops-harness` and `qodercli plugins update aegisops-harness@aegisops-harness`, then verify the installed version and path. Local edits at an unchanged version are best tested with `--plugin-dir`. To remove the installation, run `qodercli plugins uninstall aegisops-harness@aegisops-harness` and `qodercli plugins marketplace remove aegisops-harness`. Project rules and specs remain in the target repository.

Official references include [plugins](https://docs.qoder.com/cli/plugins), [the manifest](https://docs.qoder.com/cli/plugins-reference), [skills](https://docs.qoder.com/cli/Skills), [subagents](https://docs.qoder.com/cli/subagent) and [hook events](https://docs.qoder.com/cli/hooks-reference).

### Requirements

| Tool | Used by |
|---|---|
| `python3` | All hooks and `scripts/` |
| [`gitleaks`](https://github.com/gitleaks/gitleaks) | Secret gate on `git commit` / `git push` (fails closed when missing) |
| `gh` (GitHub) or Bitbucket Cloud credentials | Opening, checking and merging PRs (`scripts/pr.py`), the integrate gate |
| `.qoder/rules/` | Project conventions and plugin rules installed with `aidlc rules init` |
| `.aidlc.json` in the target repository | Pins the verify command the gates trust (`aidlc config init`, `--stack java|node|go|rust|php|python` for a starting point, with `--lint`, `--secrets` and `--mutation` naming the guardrails the command runs); without it `aidlc verify` stops |
| `ruby` (optional) | Full YAML parsing in `tools/check-setup.py` (when PyYAML is absent) |

### Bitbucket Cloud

`scripts/pr.py` chooses Bitbucket for a `bitbucket.org` origin. Git handles the push. Provide API access for PR operations through your shell or a secret manager.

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

`spec.md` records intent and acceptance criteria. `plan.md` and `tasks.md` document the approach and the test for each task. `aidlc advance <slug> verified` reruns the pinned suite, checks `review.md` and ticks the test criteria it proved. The Qoder reviewer runs in a fresh context and inherits the session model. Its instructions limit Bash to read-only inspection. Enforce permissions separately. A human authorizes merge and deployment.

For changes over 2,000 lines, include a `Size:` line in the PR body explaining the scope. Stop for three failed attempts at the same cause, data deletion or migration, a conflict with the spec, or a change to a protected path.

## 🔒 Enforce it in CI

Once per repository, by a person:

1. **Pin the verify command.** `python3 <plugin>/scripts/aidlc.py config init` reads the build and pins every kind of test (or `--cmd "<full test suite>" --junit "<report glob>"`) and writes `.aidlc.json`; an existing one is never edited by the agent. Keep the reports git-ignored and merge the file to the default branch: the gates read it from there, so a branch cannot swap its own exam.
2. **Run the gate on pull requests.** After your own toolchain setup:
   ```yaml
   - uses: actions/checkout@v4
     with:
       ref: ${{ github.event.pull_request.head.sha }}
       fetch-depth: 0
   - uses: TeaSui/aegisops-harness/.github/actions/aidlc-gate@<tag-or-sha>  # not @main: the gate is the trust anchor
   ```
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

The plugin stores rule sources under `rules/`. Installation into each project is described in [project setup](#set-up-each-project).

| Kind | Holds | Here |
|---|---|---|
| `rules/` | What is always true, in any stage; short, each rule with its why and what to do instead (4 KB budget) | authority, evidence, execution, spec-integrity, stop-and-ask |
| `skills/` | A procedure with steps, one stage or task; user-started ones (`disable-model-invocation`) are the former commands | the six stages, `aidlc`, `approve`, `fix`, `test-driven-development`, `generate-service-docs`, `upgrade-service-docs` |
| `hooks/` | What a script can refuse deterministically | session paths, approvals, secrets, spec and config edits, merges |
| `agents/` | A role that needs its own context | `aegisops-harness:code-reviewer` (review and readiness) |
| `references/` | Data read on demand | documentation layout, security checklist |
| `scripts/` | Code the skills run | `aidlc`, `pr.py`, ... |

A rule a hook can enforce is a hook (the spec guard); a rule only judgement can hold is a rule.

## 🤖 Agents

| Agent | Used in | Model |
|---|---|---|
| `aegisops-harness:code-reviewer` | review: the one reviewer, with a checklist (every `pass` names its evidence); plan, on delegated input: its readiness check | inherit |

## ✅ Validating changes

```bash
python3 tools/check-setup.py                                            # manifests, frontmatter, references, map freshness, version drift
python3 -m unittest discover -s tests          # gitleaks on PATH runs the secret-gate tests too
python3 plugins/aegisops-harness/scripts/aidlc.py ci --base origin/main # this repository's own lifecycle gate (.aidlc.json)
python3 tools/map.py                                                    # regenerate HOW-IT-WORKS.md after changing skills, agents or hooks
python3 evals/descriptions/run.py              # description lint
python3 evals/qoder_cli.py                     # optional installation test with Qoder CLI on PATH
```

CI runs the unit tests, `check-setup.py` and the description lint on Python 3.9 and 3.12, and on pull requests the lifecycle gate.

---

## 📄 License

MIT © [Tea Nguyen](https://github.com/TeaSui)
