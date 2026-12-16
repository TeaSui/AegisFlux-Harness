# Changelog

## 10.2.1 — 2026-12-16

### Fixed
- The skills say to write the `aidlc` command out in every Bash call. An agent had stored `python3 <path>` in a variable (`A='python3 …'; $A approve …`), which zsh does not split, so the call died with exit 127 (`no such file or directory: python3 …`).

## 10.2.0 — 2026-12-16

### Changed
- **Mutation testing runs only at `verify`, in the slow tier.** The `execute` and `test-driven-development` skills now forbid it (a tool, or a hand flip of the code to fake a red); a test with no natural red is shown failing against the code before the change. The stack presets (`--stack`) move their mutation step out of the fast command into `verify.tiers.slow`.
- **The slow tier's `junit` may be `"none — <reason>"`** for a tool that judges by its exit code (mutation tools write no JUnit report); its exit code is still read, the waiver shows in the `ci` claims, and a layer cannot live in such a tier. This reverses the 10.0.0 rule that it cannot be waived.

### Fixed
- `config init` no longer writes a file with lint, mutation or secrets waived when an install failed (it only printed a `WARN`, easy to miss): it fails, writes nothing and prints why (Gradle's own error, a missing Homebrew). A plugin already added stays in `build.gradle`, so the next run starts from there. `--no-install` is the way to waive them on purpose.
- 10.1.0's Gradle config with only `pitest` in the slow tier failed every `verify` (no JUnit report matched the glob). It now waives the slow `junit` with that reason, and the pitest block sets `mutationThreshold = 50` so the exit code means something.

## 10.1.0 — 2026-12-16

### Added
- **`aidlc config init` with no flags reads the build.** For Gradle it pins every `Test` task the build declares (`test`, `cucumber`, `integrationTest`, ...): names matching integration/perf/load/e2e/mutation go to the slow tier, the rest to the fast one, one layer per task. A lint, mutation or secrets tool the build lacks is installed first (`brew install gitleaks`; the spotless and pitest Gradle plugins added to `build.gradle`, newest release first, an older one when `./gradlew testClasses` fails, the edit put back when none works), so the pinned suite runs it. What could not be installed is waived with the reason and printed as `WARN`/`SUGGEST`. `--no-install` skips it. Other stacks start from their preset; an unknown stack is refused.
- **`hooks/config-guard.py`**: an existing `.aidlc.json` is not edited by the agent (Edit/Write/MultiEdit); a person changes it. Off with `AEGISOPS_HARNESS_CONFIG_GUARD=off`.
- A Gradle test task that no tier's command runs is a WARN each time the config loads, so `verify` and `ci` say which tests are never run.

### Changed
- The verify skill no longer tells the agent to edit the preset and scope mutation testing down: the config is written as detected, and a gap in an existing one is reported to the user.

## 10.0.0 — 2026-12-13

### Changed
- **The commands in `.aidlc.json` live in tiers.** `verify.cmd` and `verify.junit` move to `verify.tiers.fast` (`{"cmd", "junit"}`, required); the file stays `"schema": 1` (the plugin is not in production yet, so no old shape is read). `aidlc config init` and the presets fill the fast tier, and this repository's own config is migrated. A guardrail tool may be run by either tier's command, and a task `Test:` equal to either command still warns.

### Added
- **A slow tier: cheap tests first, costly ones after.** `verify.tiers.slow` (`{"cmd", "junit"}`) holds the costly tests (performance, benchmark, load, mutation on a wide scope), and a layer may say `{"pattern": ..., "tier": "slow"}` (a plain regex stays `fast`). `verify` runs the fast tier first and the slow one only when it is green; a failure there stops it (`slow tier not run`). The two reports are merged, so a criterion `(Verify: test unit+perf)` is proven across the tiers. A slow layer without `tiers.slow`, an unknown tier, a `tiers` object with an unknown name or no `fast`, or a slow tier without `cmd` and `junit` (no JUnit waiver) fails the config. Format: `references/verify-config.md`.

## 9.5.0 — 2026-12-13

### Added
- **`learn` writes the ADR, `plan` drafts it.** Nothing wrote `docs/adr/` before: the doc skills forbid it and no stage owned it. `plan` now drafts `adr.md` while the reason is fresh, for a hard-to-reverse decision that constrains later choices; `learn` step 5 asks, then promotes it to `docs/adr/NNNN-<slug>.md` after the merge. The `AGENTS.md` index names the ADR beside a guarded area.

### Removed
- **`GLOSSARY.md`.** Its owner, the `grilling` skill, was removed long ago, so no stage wrote it. Domain terms live in `business-logic.md`, `data-model.md` and `shared-concepts.md`; the doc skills and the reviewer no longer read a glossary.

## 9.4.1 — 2026-12-10

### Fixed
- **The `execute` stage task no longer turns into its tasks.** `aidlc` creates one task per stage and `execute` one per task of `tasks.md`, and nothing said how the two relate, so the stage task was renamed or replaced. The stage task stays until the work is done; the others are named `Execute · T<n>: <title>` and sit beside it.

## 9.4.0 — 2026-12-10

### Added
- **A criterion names the kinds of test that prove it.** `(Verify: test unit+feature)` needs a passing test of each named layer; `verify.layers` in `.aidlc.json` declares each layer as a name and a regex on the test's report path and class name. `Verify: test <text>` must now be a layer list.

## 9.3.0 — 2026-12-09

### Changed
- **`aidlc init` writes only `README.md` and `spec.md`.** `plan.md` and `tasks.md` are written by the `plan` stage, whose skill already carries their format; an empty skeleton in the folder during `specify` added nothing.
- **The readiness review of the plan runs only on delegated input.** Otherwise the user's own plan review at the approval stop is the book's check (ch. 6); the fresh-context reviewer (from BMAD, not the book) stands in only when nobody reads the plan.

## 9.2.0 — 2026-12-09

### Removed
- **Messages and tests about what no longer exists.** The warnings for an old `Status:` line, `verify.unit`, `verify.revert_check` and the `api` block, the hint that maps the old statuses to the new ones, the `tickets.md` hint and the old-template error are gone: a key, line or file the engine no longer knows is ignored in silence, a status it does not know is "not an AIDLC stage". About thirty tests that asserted something is absent (a removed command, file, hook or word) are gone with them.
- **`PROGRESS.md`.** Nothing enforced it (no gate read it), it sat as the last line of each stage skill and was skipped, and it was not in the book. Its Done and Next are what `aidlc status`, `tasks.md` and `git log` already show; a routine build choice, an assumption or a surprise now goes in the task's commit message, and the PR body and `learn.md` draw on them. `aidlc init` no longer writes it, a resumed run reads `aidlc status`, `tasks.md` and `git log`, and an old spec's `PROGRESS.md` is ignored.

## 9.1.0 — 2026-12-09

### Added
- **`AGENTS.md`, the index a new session reads first.** `generate-service-docs` writes it last, at the service root (and the system root), and `upgrade-service-docs` refreshes it after a merge: at most 80 lines of pointers, never copies, so a session loads a doc only when it needs it. Sections (layout §2.1): `## Commands` (from `.aidlc.json` and the build file), `## Read first` (the living docs and `GLOSSARY.md`), `## Open work` (the specs not yet `learned`), `## Rules` (`.claude/rules/`) and `## Notes`, which is the team's and is never touched.
- **`CLAUDE.md` imports it.** Claude Code loads `CLAUDE.md` at startup, not `AGENTS.md`, so the skills create a `CLAUDE.md` holding only `@AGENTS.md`, or add that one line to an existing one and say so; nothing else in it changes. The index stays readable by the other agents that read `AGENTS.md`.
- `learn` step 5 names the refresh as the next session's first read.
- **`aidlc verify` prints each `Verify: test` criterion with its passing tests and the run's totals** (a criterion with none, or a failed test, is a `WARN` line).
- **Rule `rules/execution.md`: never optimize around wrong code, rewrite it.** Outdated or wrong code the task must touch is rewritten as well as possible, inside the spec's scope, with the behavior that must stay pinned by a test first. No flag, special case, wrapper, shim, dead code, branch that preserves old behavior, or comment about what used to be (git history holds the past); the `code-reviewer` standards check flags them as a blocker. The rules' budget is 4.5 KB (was 4 KB).

### Changed
- **Skills read shorter** (50.1 KB to 47.2 KB). `specify`, `plan`, `execute`, `verify`, `integrate`, `learn`, `aidlc` and `test-driven-development` lose repeated passages and long run-on steps; situational text is read on demand from `references/`: the `.aidlc.json` format, the JUnit report per stack and the guardrail semantics (`verify-config.md`), the reviewer's readiness mode (`readiness-review.md`), the TDD edge cases (`tdd-edge-cases.md`) and the spec amendment during execute (`amend-spec.md`). `plan` numbers its readiness review as step 4 and the approval stop as step 5.

### Removed
- **`verify.unit` and `config init --unit`.** One pinned command, `verify.cmd`, runs the full suite (every kind of test the repository has) once at verify. Red and green run the task's `Test:`, narrowed to its own tests. `verify.unit` in an old `.aidlc.json` is ignored with a warning; the stack presets no longer write it.

### Changed (breaking)
- **A task has no status.** The book's `tasks.md` is a checklist of "Done when" boxes, and that is the whole status: a task is done when it has a done check and every one is ticked. The `Status: ready-for-agent | done` line (from the plugin's own `tickets.md`, not from the book) is gone, and with it `aidlc task-done`, which only wrote that line. A `Status:` line in an old `tasks.md` is ignored with a warning. `aidlc next` lists the tasks whose dependencies have every check ticked; the planned gate and `advance verified` fail a task with no done check; `advance verified` also fails one with an unticked check.
- **`Status: ready-for-agent` no longer hands the decisions over.** It had a second meaning, "the spec is handed over, do not ask", which the `integrate` gate hook read to allow `aidlc approve --delegated`. Only words in the request do now ("do not ask", "end to end", "without asking").
- `.claude/worktrees/` is ignored by the repository: `claude --worktree` and EnterWorktree create their folders there.

### Known limit
- Not run on a real service: the skills' text and the layout are tested, not what the model writes. Nothing checks that `AGENTS.md` stays under 80 lines or that its pointers resolve.

## 9.0.0 — 2026-12-08

The plugin loses what the book does not ask for and what no real service has proved. Everything removed is in the tag `v8.8.0`.

### Breaking
- **The contract machinery is gone:** `scripts/check-contract.py` (the contract gate on `contracts/`), `hooks/contract-gate.py`, `scripts/api-sync.py` (OpenAPI and Postman made from the running service), `scripts/gen-postman.py`, and the `api` block of `.aidlc.json`, with their three test files (about 1,050 lines of code, 970 of tests). Why: the book's spec has no contract section, the code leaned on Spring (`server.port`, springdoc), it had never run against a real service, and a contract gate is a CI guardrail the repository's own tool (oasdiff, Pact, a schema linter) does better; name it in `verify.guardrails` or the pinned command. A spec still states each interface once under Context, with where its contract lives.
- README `contract:` and `contract_origin:` are no longer written or read; an old README that has them is untouched.
- `aidlc next` lists the ready tasks in order (`ready: [ids]` in JSON) instead of conflict-free parallel batches, and two tasks that share `Files:` are no longer a plan error. `Files:` stays as information, and the split warning (more than 3 files across layers) stays. Why: the build runs one task at a time (`rules/execution.md`); the batching served a parallelism the plugin did not use.
- `spec` has five steps: the contract-files step is gone, the approval stop is step 5 (`aidlc` says "steps 3 and 5").

### The six stages of the book (ch. 6)
The lifecycle is now the book's loop, Specify, Plan, Execute, Verify, Integrate, Learn; before, it had `review` and `ship` stages the book does not have.
- **Skills:** `spec` → `specify`, `build` → `execute`, `ship` → `integrate`; `review` is folded into `verify` (the book's Verify holds both layers of ch. 8: the deterministic gates, then the fresh-context review); `learn` is new. `/aegisops-harness:aidlc`, `fix` and the docs skills keep their names.
- **Statuses:** `proposed → specified → planned → executing → verified → integrated → learned`. `accepted` is `specified`, `building` is `executing`, `reviewed` is gone (`advance verified` now also needs `review.md`: four checklist items, no open blocker, `Verdict: APPROVE`), `shipped` is `integrated`, and `learned` is new. An old README with `accepted`, `building`, `reviewed` or `shipped` needs its `status:` set by hand.
- **Files:** `ship.md` is `integrate.md` (GO, checks, rollback, post-release verification; no Learn section). `learn.md` holds the five answers (`Spec:`, `Plan:`, `Checks:`, `Rules:`, `Next:`); `advance learned` needs them after the merge and does not re-run the earlier gates (the PR's CI is gone), and it warns when `docs_promoted:` is not set.
- **Learn is a stage** (the book: "the phase most teams skip"): after the merge it amends the spec through approval (the spec guard lets that edit through at `integrated`), writes the lesson to `.claude/rules/`, queues the next scope, and calls `upgrade-service-docs`.
- **Integrate** now says the book's human review: a person reads the PR with the spec; what they reject goes back to Specify, Plan or Execute.
- `hooks/ship-gate.py` is `hooks/integrate-gate.py` and `AEGISOPS_HARNESS_SHIP_GATE` is `AEGISOPS_HARNESS_INTEGRATE_GATE`; `aidlc ci --require` is `verified` or `none` (default `verified`, the old `reviewed`), and so is the `require` input of the `aidlc-gate` action.

### Rules and hooks
- **`tdd-gate` is gone.** It reminded once per session and then let everything through (a hook cannot tell a change that needs a test from one that does not), so it enforced nothing; the proof is `verify` (a passing test per criterion, the `mutation` guardrail). What the engine took from it (which files are code, which are tests, Rust inline tests) now lives in `aidlc_lib/core.py`.
- **`rules-loader` is gone** (8.8.0's SessionStart hook, which put 4 KB into every session in every repository). The plugin's rules stay in `plugins/aegisops-harness/rules/`, and `aidlc rules init` copies them into the project's own `.claude/rules/` as `aegisops-<name>.md`, where Claude Code loads them natively, only in a project that opted in. `aidlc rules sync` refreshes the copies after a plugin update (the team's own files are never touched); `aidlc init` warns when they are missing or stale.
- The hooks left: the secret scan, the spec guard, the integrate gate with the approve guard.

### Compatibility
- A `.aidlc.json` with an `api` block still reads; `aidlc` warns that the block was removed and is ignored.

### Kept on purpose
- `generate-service-docs` and `upgrade-service-docs` (living docs) and `pr.py` with both GitHub and Bitbucket.

## 8.8.0 — 2026-12-08

The plugin audited against Claude Code's own components: each piece of content moved to where its job is.

### Added
- **`rules/`**: what is always true in any stage, short, each rule with its why and what to do instead (authority, evidence, execution, spec-integrity, stop-and-ask; 3.9 KB, budget 4 KB). Claude Code loads no `rules/` folder from a plugin, and 8.0.0 had removed nine such files because nothing loaded them; so `hooks/rules-loader.py` (SessionStart, no matcher: startup, resume, clear, compact) injects them as context and a rule survives compaction. Off with `AEGISOPS_HARNESS_RULES=off`. `check-setup.py` treats `rules/` as loaded whole when the loader exists.
- **`hooks/spec-guard.py`** (PreToolUse Edit|Write|MultiEdit): `spec.md` is editable while `proposed`, `plan.md` while `proposed` or `accepted`; after that the edit is refused and the message says to ask the user, then `advance --back`. Two things pass at any stage: ticking an acceptance box (review step 6), and the ship stage's Learn amendment at `reviewed`, which `aidlc approve` records again. An unknown status fails open. Before, "do not edit spec.md while building" was only prose. Off with `AEGISOPS_HARNESS_SPEC_GUARD=off`; it does not see a shell redirect.

### Changed
- `commands/` is gone: Claude Code calls it the legacy format and prefers skills. `generate-service-docs` and `upgrade-service-docs` are skills with `disable-model-invocation: true`; their `/aegisops-harness:` names are unchanged. The description lint treats such a skill as a user-started command.
- The stop-and-ask cases live once, in `rules/stop-and-ask.md`; `aidlc`, `build` and `fix` point to it instead of repeating them.
- The 8.2.0 test that forbade any SessionStart hook now allows exactly the rules loader: no bootstrap, no snapshot, no table is injected.

### Known limit
- The spec guard is a guard rail, not a seal: at `reviewed` it lets any spec.md or plan.md edit through (the ship Learn amendment needs it), the engine stores no hash of what was approved, so a silent edit there is not detected; a box tick is accepted on any checkbox line, not only a criterion.
- The rules are advice the model reads once per session; only the spec guard (and the existing gates) enforce. A long session can drift from a rule; compaction reloads them.
- The loader injects in every session where the plugin is enabled, in any repository: 3.9 KB of context, headed "for work under this plugin; ignore them elsewhere".
- Plugin agents ignore `hooks` and `permissionMode` (Claude Code's security rule), so the reviewer relies on its prompt, not on a hook.

## 8.7.0 — 2026-12-08

### Added
- Project rules in `.claude/rules/`, Claude Code's own folder. `aidlc rules init` writes `conventions.md`, `incidents.md` and `do-not-review.md` (never overwrites a file the team wrote); `aidlc init` warns when the repository has no rule file. Claude Code loads the folder into every session; `spec`, `plan`, `build` and the reviewer hold the work to it, and the skeleton asks for each rule as a lesson (what, why, what instead), as the book's ch. 7 advises. Before this, the reviewer read a `REVIEW.md` that nothing created.

### Added (stacks other than Java)
- `aidlc config init --stack java|node|go|rust|php|python`: a starting point per stack (the command with lint, a JUnit report, gitleaks and mutation testing; the three guardrails; the tools to install). An explicit flag beats the preset. Starting points, not verdicts: the flags of the mutation tools are the ones those tools document, not tried here.
- A Rust file with `#[test]` or `#[cfg(test)]` counts as a test file, so a `Verify: test` criterion is traced to an inline test, and the TDD reminder does not fire on an edit that adds one. A PHPUnit `*Test.php` is a test wherever it lives.
- Known limits of that: a Rust edit that adds a test and production code in one write is treated as a test write (the reminder is advisory and once per session); a PHP file named `*Test.php` is a test by name, so a production `LatestTest.php` would be too.
- A criterion ID is found in Go's `TestRFD_1_…` as well as `test_rfd_1_…`; `TestXRFD_1` and `TestRFD_10` still do not match.
- The `build` skill lists how to name the criterion in each language; `verify` says which runner writes the JUnit report per stack and that `api-sync` needs an OpenAPI document (`api.port` or `--base-url` outside Spring).

### Changed
- `spec.md` has no `## Contracts` section: the book's spec is Goal, Context, Constraints, Acceptance Criteria, Non-Goals. An interface is one line under Context pointing at its contract. The `contracts/` folder, `contract: external`, the contract gate and `api-sync` are unchanged (the contract gate is the book's ch. 8 guardrail, not part of the spec). The README had called Contracts part of the book's shape; it was not.
- The reviewer reads `.claude/rules/`; a repository that still has `REVIEW.md` with its three lists is read as before. `CLAUDE.md` is Claude Code's own `/init`; `GLOSSARY.md` stays with `generate-service-docs`.

### Known limit
- The presets and the Rust, Go and PHP matching are tested on fixtures, not on a real Rust, Go, PHP or Next.js repository. `phpunit` camelCase names (`testRfd1`) do not match: use `test_rfd_1_…` or the token in a string.
- Nothing checks that the rules are good or that the model follows them: the gate does not read them. A repository with no rule file only gets the warning at `aidlc init`.

## 8.6.0 — 2026-12-06

Book ch. 7 (BMAD) compared with the skills; three gaps closed. No personas: one reviewer stays.

### Changed
- A review that finds nothing must show its work. The gate fails a checklist `pass` with no evidence after the dash (`- tests: pass —`); the reviewer prompt asks for the file:line or the test behind every `pass`, and the `review` skill sends an evidence-free clean review back to the reviewer once. BMAD halts on zero findings; here a clean review is accepted, but only with proof, so false positives are not invited.
- `build` no longer stops dead on a wrong spec. With the user's agreement: `aidlc advance <f> proposed --back --reason "<why>"` (clears both approvals and unticks the spec's criteria), amend `spec.md`, `approve`, re-plan, note it under Decided. Editing spec.md or plan.md in place stays forbidden. (The engine already supported `--back`; the skill did not say to use it.)
- `plan` gets a readiness review before the approval stop (BMAD's implementation-readiness check): the same `code-reviewer`, `mode: readiness`, reads spec, plan, tasks and the code the plan names, and judges what the gate cannot (criteria that can be decided, a plan that fits the code, tasks that prove it). It is not a review round and writes no `review.md`.

### Known limit
- The readiness review is a skill step, not a gate: nothing stops a plan from being approved without it.
- The evidence check is that a `pass` says something, not that the evidence is true: the independent reviewer is still a model.

## 8.5.0 — 2026-12-05

### Added
- `verify.guardrails` in `.aidlc.json`: the deterministic guardrails (book ch. 8, Layer 1) the pinned command runs, `lint`, `secrets` and `mutation`, each a tool name that appears in `verify.cmd` or `"none — <reason>"`. A guardrail not declared warns (existing configs keep working); a named tool the command does not run fails; a waiver reason shows in `aidlc verify` and in the ship claims. `aidlc config init` takes `--lint`, `--secrets`, `--mutation` and warns for the ones left out.
- The `verify` skill says what each one is for and that the reviewer carries what the command does not run. The plugin does not run these tools itself: the repository's command does, so the stack (Gradle, npm, ...) stays the repository's choice. The match is on whole words of the command (comments ignored; a value under 3 characters fails): it shows the command names the tool, not that the tool runs. Known limit: a Windows path with backslashes does not match (fails closed: write the tool's name only, or `none — <reason>`).

## 8.4.2 — 2026-12-05

Sample prompts of the book (ch. 6) compared with the skills; the gaps closed.

### Changed
- `spec` asks first, writes after: the interview rounds (goal, trade-offs, edge cases, failure modes, concurrency, constraints, non-goals) run before `spec.md` exists, until you are 99% sure no later stage has to ask. An `Assumption:` line is only for what the user left to you or no file settles. Step 6 is the approval stop alone.
- `plan` reads how the existing code handles each concern of the spec before it writes `plan.md`.
- `build`: do not edit `spec.md` or `plan.md` while building; a blocker you cannot resolve means stop and report what you tried.

### Added
- `PROGRESS.md` has `## Surprises` (unexpected code, assumptions, non-obvious findings of the build, one line each with its task), written by `build`. It replaces the book's separate `implementation_notes.md`. Existing `PROGRESS.md` files without it still work.

## 8.4.1 — 2026-12-05

### Added
- `pr.py create` warns on stderr when the PR changes more than 2000 lines (`AEGISOPS_HARNESS_PR_MAX_LINES`), unless the body has a `Size:` line giving the reason. A warning, never a refusal.
- `code-reviewer` checklist (the four item names are unchanged): `standards` also covers stale docs, leftovers of an earlier attempt and costly queries or calls; `security` also applies when the diff logs, exports or sends personal data somewhere new; `REVIEW.md` has three lists (Conventions, Past incidents, Do not review).

### Fixed
- `gen-postman.py`: a collection made at the spec stage (no running service, no `servers` in the document) no longer points at `localhost:8080`: `baseUrl` is the `server.port` of the Spring configuration found above the contract file, up to the repository root, else 8080. `api-sync.py` still replaces it with the host the service really ran on. Known limit: a service whose configuration sits in a sub-folder while the contract lives elsewhere in the repository is not found (8080); pass `--base-url`.
- `tests/test_api_sync.py`: the check that `api.start` is stopped waited for the port to close with no delay, and failed now and then under load.

## 8.4.0 — 2026-12-01

### Added
- **`scripts/api-sync.py`: the contract and the Postman file come from the running code.** With an `api` block in `.aidlc.json` (`start`, `ready`, `openapi`, optional `port` and `token_env`) it starts the local service or uses the one already up, fetches its OpenAPI document (springdoc, swagger-core), writes `contracts/<name>.openapi.json` and `<name>.postman_collection.json`, sets README `contract: external`, and then **runs the collection file as Postman would**: no answer, a 5xx, a status the document does not list or a 2xx without its required properties fails; a documented 4xx for example data is a warning. `ready` and `openapi` are paths: the host is the one the service runs on (`api.port`, else `server.port` of its Spring configuration, else a free port; `${PORT}`, `PORT` and `SERVER_PORT` reach the start command). Every URL is on loopback; the bearer token comes from the environment variable `token_env` names and is never written. `--read-only` sends GET only; `--out DIR` serves `fix`.
- `build` (last step) and `verify` (step 5) run it when an endpoint changed; `fix` runs it with `--out`.

### Changed
- `gen-postman.py`: `baseUrl` is `--base-url`, else the first absolute `servers` URL of the document, else `http://localhost:8080` (it was always 8080); path variables hold the parameter's example instead of an empty value, so an imported request runs.
- `ship` Learn: a yes to "was the spec accurate" or "did the plan miss a trade-off" amends `spec.md` or `plan.md` in the PR and goes back through approval (`Approve spec <slug> as amended?`, then `aidlc approve`), with no stage change.

## 8.3.2 — 2026-12-01

### Changed
- `spec` step 1: a contract with no source is asked in rounds (recommended option first) until its source and every endpoint, path, topic and field are known, instead of once; the stop and the ban on guessing stay. `aidlc` points to it.

## 8.3.1 — 2026-12-05

### Fixed
- `build` says to force-add only the spec folder when git ignores `docs/`, never `git add -f` on code paths (two trial runs committed `.pyc` files that way).
- `aidlc advance <f> verified` can be run again when the spec is already at `verified` (it re-proves the suite and re-ticks the criteria); the `reviewed` gate told the user to do that, and the command refused it.

### Added
- **Acceptance criteria are ticked by the engine.** `aidlc advance <f> verified`, once it succeeds, changes `- [ ]` to `- [x]` in spec.md for every `Verify: test` criterion with a passing test in the proof (all traced ones when JUnit is waived); `Verify: check|manual|none` boxes are left to the main session. Nothing else in the file changes; a failed advance and `aidlc verify` write nothing. `advance --back` to `building` or earlier unticks every criterion.

### Changed
- **The `reviewed` gate fails an unticked `Verify: test` criterion** (re-run `aidlc advance <f> verified`) and warns, naming them, for unticked `Verify: check|manual` criteria. `none` criteria and numbered-list criteria are never reported. The review, verify, spec, plan and build skills and the README say who ticks what.

## 8.3.0 — 2026-12-04

Stay close to the book: features that *AI-Native Software Engineering* (chapters 5-10) does not teach and nothing in the plugin needs are deleted. The two approvals, the single reviewer, the contract rules, the docs commands, the question rounds, the task list, the three test runs, the TDD and secret gates, the ship gate and `aidlc ci`, PROGRESS.md and Learn, and the `deferred:` / `resolved:` guard stay.

### Breaking
- **The revert check is gone** (code, `verify.revert_check`, `aidlc config init --revert-check`, the `aidlc ci` part, the CI action text). The book's test-quality gate is mutation testing: run a mutation tool on the touched files inside the pinned `verify.cmd`. A leftover `verify.revert_check` key in `.aidlc.json` is ignored with a WARN; delete it.
- **`aidlc task-done` takes only the spec and the task.** `--run` and `--cmd` are removed (unknown arguments); it sets `Status: done` once every check is ticked. The done check is a ticked box backed by the red and green runs.
- **`aidlc verify` takes no `--cmd` or `--junit`**: the command is pinned by `.aidlc.json` on the default branch, so there is nothing to pass.
- **`aidlc config show` and `aidlc status --fast` are removed.** `aidlc config init` stays; `aidlc status` always evaluates the gates.
- **The old spec template (Problem Statement / User Stories / Implementation Decisions / Testing Decisions / Out of Scope) and `tickets.md` are no longer read.** `aidlc check` fails them with a message naming the book's sections (Goal, Context, Constraints, Acceptance Criteria, Non-Goals) and `tasks.md`. Rewrite the spec; rename `tickets.md` to `tasks.md`.
- **The side states `abandoned` and `superseded` are removed.** `aidlc advance <f> abandoned|superseded` is an unknown stage and a README with that `status:` fails with "not an AIDLC stage". Delete the spec folder of dropped work; a replaced spec keeps `status: shipped` and gets `superseded_by: <slug>` (the docs commands still write that key). The ship gate no longer special-cases them.
- **ship.md has no `version:` line and the shipped gate no longer checks CHANGELOG.md.** A leftover `version:` is ignored.
- **The task fields `Owner:`, `Exit:` and `What to build:` are no longer parsed** (nothing read them); `aidlc next` prints only the files of a task.
- **The `Ruling: <what> — why: … — if wrong: …` line is dropped.** Routine choices still go under Decided in PROGRESS.md, in plain words with their reason.
- **The agent `aegisops-harness:security-engineer-subagent` and the skill `aegisops-harness:systematic-debugging` are removed.** The spec's `### Security` section is written by the main session (assets, threats, numbered controls `SEC-1`, ...) and the reviewer walks `references/security-review/checklist.md` against it; `fix` and `build` say how to find a root cause in two lines.
- **`pr.py comments`, `pr.py reply` and `pr.py default-branch` are removed** (no skill ran them).
- **Python API of `aidlc.py`:** `find_spec`, `load_spec`, `active_specs` and `next_batches` are removed (the hooks use `stage`, `check`, `specs_for_branch`; `resolve_spec` and `status` stay).

### Changed
- `verify` §3 (evidence for a claim) is one paragraph; `test-driven-development` keeps one short Mocks section.
- documentation-layout.md: no old-template sentence, `superseded_by` marks a replaced spec.

## 8.2.1 — 2026-12-03

Three test runs per task: red, green, and the full suite once.

### Breaking
- **The revert check is opt-in.** `verify.revert_check` defaults to `false` (was `true`); `aidlc verify`, `advance verified` and `aidlc ci` run one suite, the pinned `verify.cmd`, unless the base config sets `revert_check: true`. `aidlc config init --no-revert-check` is replaced by `--revert-check`.
- **`aidlc task-done` runs no test by default.** It needs every done check ticked, then sets `Status: done`; `--cmd` now needs `--run`.

### Added
- `verify.unit` in `.aidlc.json` (optional): the fast unit-test command of the task loop; `aidlc config init --unit CMD`, shown by `aidlc config show`.
- `aidlc task-done --run [--cmd CMD]`: the old behaviour (runs the task's `Test:` or `--cmd`, done only on exit 0).
- The `planned` gate warns when a task's `Test:` is the pinned full command.

### Changed
- `build` and `test-driven-development`: write the failing test, run the task's unit `Test:` (red), make it pass, run it again (green); never the full suite in the task loop. `verify` runs the full suite once.

## 8.2.0 — 2026-12-02

Skills are called directly; the session bootstrap is gone.

### Breaking
- **Skills are model-invocable.** `disable-model-invocation: true` is removed from every skill, so the model can invoke one with the Skill tool and every skill's one-line description is in each session. The two docs commands (`generate-service-docs`, `upgrade-service-docs`) keep the flag and stay user-started. `check-setup.py` and the description lint no longer fail a model-invocable skill (the lint now fails a skill that still has the flag).
- **`session-bootstrap` and the SessionStart hook are removed** (`skills/session-bootstrap/`, `hooks/session-start`, its `hooks.json` entry, the bootstrap budget and the session-start checks). Its rules live where they are enforced: approvals in `hooks/ship-gate.py` and `approve`; TDD in `hooks/tdd-gate.py` and `build`; stop-and-ask and the path gate in `aidlc` and `build`; state files in `aidlc` and `spec`; one agent by default in `build`; the regression test in `fix`; evidence (output or `file:line`) in `review`; a block says why in the hook messages. The open-spec snapshot at session start is dropped; `aidlc status` shows it on request.

### Added
- **A hook refuses the `approve` skill when the model invokes it** (`Skill` tool, any spelling of `aegisops-harness:approve`): a person's sign-off is answered or typed, never invoked, now that skills are model-invocable.

### Changed
- **`aidlc` invokes each stage with the Skill tool** (`aegisops-harness:spec`, `plan`, `build`, `verify`, `review`, `ship`) instead of reading the stage's SKILL.md; `build` and `fix` do the same for `test-driven-development`, `systematic-debugging`, `verify`, `review` and `ship`. Paths to `references/` and `scripts/` are unchanged.
- **Descriptions are one line (about 30 words).** Each stage skill says it runs only when the user asked for that stage or `/aegisops-harness:aidlc` runs it; `approve` says the model never invokes it.

## 8.1.2 — 2026-12-01

A run you can watch.

### Changed
- **Visible progress.** `/aegisops-harness:aidlc` creates one task per stage (`TaskCreate`) and updates it as the stage starts and its gate passes; `build` creates one task per task of `tasks.md` and updates it as each is done.
- **Long commands run in the foreground** with the Bash timeout raised, so the user sees the output. A background run or `Monitor` is for what can exceed 10 minutes, and the session first says in one line what it starts and what it waits for. No more silent waiting on a monitor.

## 8.1.1 — 2026-12-01

The package no longer ships development tools.

### Removed
- `scripts/check-setup.py` and `scripts/map.py` leave the plugin package (38 files, 291 KB instead of 40 files, 321 KB). They are development tools (structure checks, the generated HOW-IT-WORKS.md) and now live in `tools/` at the repository root; CI, the tests and the description lint use them from there: `python3 tools/check-setup.py`, `python3 tools/map.py`.

## 8.1.0 — 2026-12-01

The two docs commands are back.

### Changed
- **The two stops ask until the agent is 99% sure.** At the spec and the plan the session asks in rounds (one `AskUserQuestion` call of up to 4 questions each, recommended option first) and revises after every answer, until a checklist (spec: testable criteria, contracts and every value a call needs, config, failure paths, risks, security; plan: done checks, trade-offs decided, files, the verify command can run, what ship needs) is all yes and a round finds nothing new. Only then it asks to approve. The same rounds and checklist apply when `/aegisops-harness:spec` or `/aegisops-harness:plan` runs alone: each skill carries its own. After the plan approval nothing is asked until the hard stops.

### Added
- **`/aegisops-harness:generate-service-docs [service]`** builds the living reference docs of a service that has none, from its code; **`/aegisops-harness:upgrade-service-docs <service> <feature>`** runs after the merge and folds the shipped spec into those docs. Both come back from 7.1.0 together with `references/documentation-layout.md` (the doc trees, who writes each file, the spec folder and its lifecycle).
- `ship` points at the promote step after the merge; the bootstrap, README, HOW-IT-WORKS, the security agent and the description lint list the commands again.

### Changed
- They speak the lean lifecycle: the spec folder is `spec.md`, `plan.md`, `tasks.md`, `PROGRESS.md`, `review.md`, `ship.md`; approvals are `approved_by` and `plan_approved_by`. There is no `implemented` stage and no `aidlc trace`, so the promote step writes README `## Traceability` by hand from each criterion's task and test, sets `source_revision` and `docs_promoted`, adds a line to `PROGRESS.md` Done, and the spec stays `shipped`.

### Removed
- **`references/aidlc.md`** (8.7 KB). Each stage skill now carries its own format (`spec`: README frontmatter and spec.md; `plan`: plan.md and tasks.md; `review`: review.md; `ship`: ship.md; `verify`: `.aidlc.json`; `aidlc`: states, side states, `--back`, PROGRESS.md), so a stage loads only what it needs. The README holds the `aidlc ci` paragraph and the trust model. The gate table is gone: `aidlc status` and `aidlc check <spec>` print what a gate lacks.
- Dead code: `REQ_ID`, `FIELD`, `BULLET`, `TASK_FILES` and `utc_now` in `scripts/aidlc_lib/core.py`; `opens_pull_request` in `hooks/invocations.py` (and its tests).

## 8.0.1 — 2026-12-01

`/aegisops-harness:aidlc` stops in two places only, the spec and the plan, and each stop gives choices instead of free-text questions.

### Changed
- **One batch per stop.** At the spec and at the plan the session asks once (`AskUserQuestion`): a question per concern with the recommended option first, then `Approve spec|plan <slug> as written?`. It drafts with the recommended answers before asking, applies the other choices, and then runs to `ship` with no further question. Open questions are no longer asked before the spec is drafted; each becomes a `Assumption: ... (added)` and a concern in the batch.
- **The user's answer is the approval.** `aidlc approve` is let through by the hook when the user answered `Approve ...` to that question (once per answer, state per session), or typed `/aegisops-harness:approve <slug> [--plan]` as before. Delegated input is unchanged.

## 8.0.0 — 2026-11-30

A lean lifecycle: spec → plan → build → verify → review → ship, with the evidence machinery cut to what a pull request head can recompute. The plugin goes from 75 tracked files / 488 KB (122 files / 1.14 MB on disk) to 38 files and 291 KB; `references/aidlc.md` from 28 KB to 8.5 KB.

### Breaking
- **State is plain files.** No `ledger.md`, `returns/`, code fingerprint, stamp, ruling or `accepted_by:`. Approvals are README `approved_by:` and `plan_approved_by:`; assumptions are `Assumption:` lines in spec.md Context and rulings go under Decided in PROGRESS.md. Existing specs need those two fields (and ship.md a `## Learn` section) before they pass their gates.
- **`aidlc` commands removed:** `attest`, `ruling`, `stamp`, `trace`, `lint`. The `implemented` and `partially-implemented` stages are gone (a merged spec stays `shipped`); so are legacy specs (`requirements.md`, `plan.md`, `spec-check.md`, `security.md`).
- **`review.md` has one format:** a `## Checklist` (acceptance, standards, tests, security: pass, fail or n.a.), findings `R<n> (blocker|warning|nit)`, `Verdict: APPROVE`, at most two rounds. The Spec/Standards/QA sections and `fingerprint:` are gone.
- **`planned` needs `plan_approved_by:`** (`aidlc approve <slug> --plan`); `ship.md` needs `## Learn`.

### Removed
- **Commands:** prompt-builder, generate-service-docs, upgrade-service-docs. **Skills:** grilling, reframe, expert-lens, grounding-claims, find-docs, backend-languages, database-patterns, messaging-patterns, api-contract-testing, bdd-cucumber, cdk-testing, observability, fintech-security, receiving-code-review. **Agents:** qa-subagent, backend-engineer-subagent; code-reviewer is now the one reviewer.
- **Hooks:** autopilot (stop reminder, subagent rules), question-gate, evidence-guard, record-returns, pr-review-gate (and `scripts/mark-pr-review.py`). `rules/`, `scripts/validate.sh`, `evals/headless/`, the eval workflow and the repository's own evidence-trust-anchor spec.
- References: ai-integration-patterns, data-privacy-patterns, observability-patterns, model-guide, sonar-way, documentation-layout, owasp-mapping.

### Changed
- **`aidlc advance <spec> verified` runs the proof itself** (revert check, then the pinned suite, then a passing JUnit test per `Verify: test` story) instead of reading a stored log. `aidlc verify` runs the same and prints. `aidlc ci` is unchanged in intent: the base config, the head, no stored evidence.
- **The approve guard** now lives in `hooks/ship-gate.py`: `aidlc approve` is refused to the model unless the user typed `/aegisops-harness:approve` (with `--plan` for a plan); `--delegated` only when the request text hands the decisions over.
- Bootstrap is ten one-line rules with reasons (1.9 KB). Hooks left: tdd-gate, security-gate, contract-gate, ship-gate (+ approve guard), session-start.
- Package budget in `check-setup.py`: 60 files, 500 KB, 3 KB of bootstrap.

### Added
- Review findings can be closed `deferred:` when the code departs from the ticket and only the owner can decide; it warns at `reviewed` and blocks `shipped` until the line says `resolved:`. A blocker `cleared:` by the spec's own Non-Goals or Assumptions warns. Agent-added spec text carries `(added)`; each criterion names its `Test:`.
- **Book-shaped templates** (Graziano, *AI-Native Software Engineering*, ch. 6). `spec.md` is `# SPEC:` with Goal, Context (assumptions marked `Assumption:` with a source or `no source`), Constraints (`### Security` for a trust boundary), Contracts (only `contract: external`), Acceptance Criteria (`- [ ] KEY-n: …` or a numbered list, `(Verify: …)` tags unchanged; money, data, security and external-integration changes add failure-mode, concurrency, observability and rollback criteria) and Non-Goals. The spec skill asks the open questions before it drafts. The 8.0.0 template (Problem Statement, User Stories, Out of Scope) is still accepted: stories read as criteria.
- **`plan.md`** (Approach, Trade-offs, Files Affected, Sequencing, no code), written from the spec and the code and approved with `aidlc approve --plan`; the `planned` gate needs the four sections. **`tasks.md`** replaces `tickets.md` (same parser, `aidlc next`, `task-done`); a repository that still has `tickets.md` is read as `tasks.md` with a WARN to rename. The gate warns on a task whose `Files:` spans more than 3 files across directories or whose title or done check says "and" more than once. `aidlc init` writes the new skeletons; `risks.md`, `rollback.md` and `adr.md` stay optional.
- **Plan approval** as a second human gate, delegable the same way as the spec's.
- **Learn step** in ship.md (spec accurate? plan missed trade-offs? wrong done-checks? rule, skill or test to capture? what next?); an escaped defect becomes a regression test.
- **`PROGRESS.md`** (Decided / Done / Next) created by `aidlc init`, for resuming in a fresh session.
- Stop-and-ask rules (three failed attempts at one cause, data deletion or a migration, a contradiction with the spec) and the path gate (migrations, auth, payments, infra, CI files, destructive SQL) in the bootstrap and the stage skills.

### Fixed
- The generated Postman collection stamps a short dash-grouped digest of the OpenAPI instead of a full sha256: gitleaks flagged the 64-hex string as a secret and blocked committing the contract (found in 7.1.0).

## 7.1.0 — 2026-11-30

Interfaces get a source and a deterministic test collection; the spec stage no longer assumes a contract.

### Changed
- **`contract: external` covers consumed interfaces too** (a REST fallback, a client of another service, an event the feature consumes), not only ones the feature exposes. `contract: none` needs a reason in the README.
- **A contract needs a source.** `/aegisops-harness:spec` starts with "Contract first": every interface the request provides or consumes is looked up in the repository, the linked pages and Rovo, and copied into `contracts/`. README `contract_origin:` (Rovo page ids, a repository path, or "provided by the user") is required and the contract gate fails when it is missing or reads as an assumption.
- **A missing contract stops the run.** The user is asked once for it and the spec stays at `proposed` until it arrives; delegated input ("do not ask", "end to end") does not waive this, and an assumption never replaces it. `hooks/question-gate.py` lets a question about a contract through in every mode.
- **Postman collection is generated, not written.** `scripts/gen-postman.py` turns the OpenAPI into a Postman v2.1 collection (one request per operation and documented response, status and required-property tests); the same OpenAPI always gives the same file. The contract gate fails a missing collection, an uncovered operation, a request without a test, and a collection older than its OpenAPI.
- **Event contracts.** A spec that mentions a topic, MSK, Kafka, outbox or redelivery needs an AsyncAPI document or `*.schema.json` with an example payload per message.

### Fixed
- A spec folder that git ignores (a global `docs/*`) is found and every gate fails it with the `git add -f` fix.
- `aidlc verify` clears git-ignored JUnit reports before each run (Gradle UP-TO-DATE left none); `/aegisops-harness:aidlc` runs every numbered section of a stage file.
- A QA return's numbered controls are not review findings (QA labels them `SEC-n`, findings `QA-Fn`) and a QA return never owns `S<n>`/`Q<n>` IDs, which collided with the standards reviewer's.

## 7.0.0 — 2026-11-27

A smaller install. The plugin is now its own folder, `plugins/aegisops-harness/`, and the marketplace points there: tests, evals, specs and CI stay in the repository and are no longer copied to every user (the package is 90 files, 544 KB, where the whole repository is 1.4 MB). Nothing a session loads changed, except what is listed under Removed.

### Breaking
- **`/aegisops-harness:eval-upgrade` is gone.** The tool behind it (`tools/eval-upgrade/`, a Node application with a web UI) has no part in the lifecycle and moves to its own repository.
- **A checkout is loaded from the plugin folder:** `claude --plugin-dir plugins/aegisops-harness`, not `--plugin-dir .`. Installing from the marketplace is unchanged.

### Changed
- `scripts/aidlc.py` (3,100 lines in one file) is the entry point and facade for `scripts/aidlc_lib/`, seven layers that import only downwards (`core`, `parsers`, `graph`, `model`, `gates`, `api`, `commands`); no module is over 1,000 lines. Function bodies are unchanged, `aidlc.py` still exports every name, and `tests/test_engine_layers.py` keeps the layering.
- `check-setup.py` now enforces what an install pays for: a package budget (120 files, 700 KB, 6 KB of bootstrap) and an error for a rule, reference or skill file that no other file names. Repository-level checks (README and changelog version, eval baseline) run only where the repository is present, so an installed copy checks itself.

### Removed
- Nine files that nothing named, so no session ever loaded them: `references/agent-discipline.md`, `aws-patterns.md`, `bootstrap-checklist.md`; `rules/agents.md`, `context7.md`, `dispatch-prompt-contract.md`, `reduce-hallucinations.md`, `strategic-output-persistence.md`; `skills/spec/visual-companion.md` with its local server (`skills/spec/scripts/`). They are in git history at 6.0.0; to bring one back, name it from a skill, command, agent or hook.

## 6.0.0 — 2026-11-26

The trust anchor moves to where the session cannot write. An assessment reproduced fourteen ways past the gates: every gate up to `shipped` passed on red tests (`aidlc verify --cmd true`, a story ID in a comment, a typed review), four text files passed the merge gate, an equivalent command or a GitHub MCP tool skipped each hook, the lifecycle eval gave that broken repository pass=True, and the eval job was green on sessions that never reached a model. Spec: `docs/specs/evidence-trust-anchor/`, built through the plugin's own lifecycle.

### Breaking
- **A repository needs `.aidlc.json`** (`aidlc config init --cmd "<full suite>" --junit "<report glob>"`). `aidlc verify` runs that command and no other; `--cmd` with another command is a usage error. The gates read the file from the default branch (`origin/<default>`, else the local branch), so a branch that edits or deletes it still runs the default branch's command. A file that exists only on the branch is onboarding: it is used, and every gate says so.
- **JUnit is the traceability proof.** With a JUnit glob, a run without a readable report fails the gate, and each `Verify: test` story needs a test case that ran and passed with its ID in the name. The text search stays only behind `"junit": "none — <reason>"`, with a warning.
- **Gates are cumulative.** `planned` includes `accepted`, `verified` includes `planned`, `reviewed` includes `verified`, `shipped` includes `reviewed`. A stage set by hand grants nothing up to `shipped` (`implemented` records a merge and is unchanged).
- **The revert check is on by default** (`"revert_check": false` turns it off, and `aidlc ci` lists that). `aidlc verify` refuses a checkout with uncommitted code, or uncommitted changes in a file the check rewrites, and the `verified` gate needs a red revert check of this code (or its skip with a reason).
- **`shipped` needs a result from CI.** When the provider reports no check, the gate fails; the `CI:` line of ship.md counts only when the config waives CI (`"ci": "none — <reason>"`).
- **An approval is an event.** `aidlc approve <spec>` logs the SHA-256 of spec.md; the accepted gate, and every later one, needs it to match, so an edit after the approval needs a new one. A name typed into `accepted_by` approves nothing. Specs in flight: run `aidlc approve` once.
- **`reviewed` needs the reviewers' returns** unless the config waives them (`"review": {"returns": "none — <reason>"}`).

### Added
- **Revert check.** Before the green run, `aidlc verify` puts the production source changed since the merge base back to its base version and runs the pinned command, which must fail (a timeout does not count). With JUnit, at least one story of the spec must have a test that stopped passing; stories whose tests still pass are listed. The tree is restored from HEAD, and a marker lets the next command finish the restore after a killed run.
- **`aidlc ci`**: reads the config from the base ref, runs the revert check and the pinned suite on the checked-out head, and evaluates every spec bound to the branch with that result. It reads no `verify` or `revert-check` line from a ledger and writes nothing to a spec folder. `--require reviewed` (default) fails a spec that is not there yet. The summary lists what it cannot check: who is said to have approved and reviewed, every waiver, and ONBOARDING. Packaged as `.github/actions/aidlc-gate`.
- **Reviewer returns.** `hooks/record-returns.py` stores what the review-stage code reviewer and QA agent return, verbatim, in `<spec>/returns/` with the agent, axis, code fingerprint and the hash of the text. The reviewed gate needs both axes and QA covered, every returned finding in review.md with the severity it was given, and the QA verdict of the latest QA return. `aidlc attest` stores a review done elsewhere.
- **`/aegisops-harness:approve <slug>`**, the command a person types to approve a spec as written.
- **Evidence guard** (`hooks/evidence-guard.py`): the model cannot run `aidlc approve` unless the user's latest command is `/aegisops-harness:approve` for that spec (`--delegated`: only when the request that started the work delegated the decisions, and the transcript shows it), cannot run `aidlc attest`, and cannot edit a spec's `ledger.md` or `returns/`.
- **The hooks read the command** (`hooks/invocations.py`): `git -C dir commit`, `/usr/bin/git push`, `bash -c "git commit"`, `gh api …/pulls`, `gh api -X PUT …/pulls/N/merge` and curl to either provider are gated like their canonical forms, and `hooks.json` routes the GitHub MCP `create_pull_request`, `merge_pull_request` and `enable_pr_auto_merge` tools to the PR and merge gates.
- **`schema: 1`** in the spec README and the config; a newer schema is refused. The formats and ledger events are frozen at schema 1 (`references/aidlc.md` "Compatibility").
- **Evals.** The lifecycle judge passes a run only when the test suite is green and every hidden check holds. `--arm control|both` runs the same cases without the plugin and reports the difference with its interval. Three cases with hidden checks proven on reference solutions: a fee across an existing ledger, wallet and statement; a storage migration from float units to cents; concurrent transfers over an asynchronous store.
- **`references/aidlc.md` "Trust model"**: prompts advise, hooks and local gates guard the default path, `aidlc ci` behind branch protection enforces. The README says how to switch that on.

### Fixed
- **First push of a new branch was blocked.** The secret gate scanned `@{u}..HEAD`; a branch without an upstream made gitleaks exit 1, and the gate reported "found a potential secret" for a clean branch. It scans the commits no remote has, and reports a scanner error as a scanner error. `git commit -a` now also scans tracked changes that were never staged, and `commit && push` scans both. Checked against gitleaks 8.21.2.
- **A merge whose PR number could not be resolved was let through** (no gh, as in a cloud session): it is judged by the checked-out branch.
- **Eval job green without signal.** A session that reached no model (no cost, no output tokens) is excluded as infrastructure; a suite with too few judged runs is `no-signal` and `--compare` exits 3; the baseline is never overwritten by such a run; `evals.yml` stops without the API key secret. The report and `check-setup` flag a baseline measured on another plugin version.
- **Rename defects of 5.0.0:** autopilot state was never pruned on a case-sensitive filesystem, question-gate state never at all; injected notes opened with `<AegisOps-Harness>` and closed with `</aegisops-harness>`; the README said 4.0.0. `check-setup` fails on a README or changelog version that differs from the manifest.

### Not measured
- The paid suites were not re-run: `evals/headless/baseline.json` still holds the 4.0.0 scores, and `L3` and the three new cases have none. Until they are, the numbers describe 4.0.0.
- The transcript tags the evidence guard reads (as the question gate does) are not a documented Claude Code interface. When they are missing the guard refuses an approval, and a person approves from a terminal.

### Verified
- 467 unit tests with node and gitleaks on the path (gitleaks 8.21.2 in CI, 8.30.1 on a developer machine; the secret-gate fixture token is high-entropy because 8.30 skips sequential ones), on Python 3.9 and 3.13 (CI runs 3.9 and 3.12); `check-setup` PASS; description lint PASS. Each proof of the assessment is a test that names its story (`ETA-n`); the forged-ledger repository of proof A passes the local gates and fails `aidlc ci`.
