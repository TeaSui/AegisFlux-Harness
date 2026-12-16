# SPEC: slim-code

## Goal
Remove as much of the plugin's and tools' Python code as can go (dead, duplicated or redundant) while every observable behavior stays byte-for-byte the same. The aim is the largest safe reduction, not exactly one half.

## Context
- Scope answers from the user: the code that runs, `plugins/` and `tools/`; `tests/` and `evals/` stay as the safety net and are not counted. Work is on a new branch from `main` in its own worktree, apart from the six unfinished specs of `feat/otel-harness-tracing`.
- Measure: non-test Python lines under `plugins/` and `tools/` at the base commit, 4606 (4094 + 512). Assumption: the base is `origin/main` after PR #38, version 10.2.0 (source: `git fetch`, plugin.json) (added).
- "Does not break any function" means: the pinned suite is green, and the behavior a user or a gate can observe is identical (CLI output, exit codes, files written, hook allow/deny and message). Nothing proves a path no test or fixture exercises; the criteria below add fixtures for the surface that exists, and that gap is named, not hidden.
- Assumption: Markdown (skills, rules, references, docs) is not "code" and is not trimmed here (source: user said "code") (added).
- Assumption: a removed unit must be proven unreachable (no caller in code, tests, `hooks.json`, skills, rules, docs, CI) or an exact duplicate of one that stays; "unused-looking" is not a proof (source: no source) (added).

## Constraints
- No subcommand, flag, hook, skill, agent, config field or exit code that exists on the base is removed or changed.
- No existing test is deleted, skipped or weakened. A test may change only because it imports or asserts a name of code that was proven dead and removed; each such change is listed with the reason in the commit.
- Behavior-preserving only: no fix, no feature, no format change in the same change.
- One deletion class per commit, so any one can be reverted alone.

### Security
Assets: the gates a session cannot talk its way past (secret scan on commit and push, spec guard, config guard, integrate gate and approve guard, CI gate). Threats: a "dead" branch is a check that rarely fires; deleting it silently lets a bypass through.
SEC-1: every hook returns the same allow/deny and the same message for the recorded payloads, including the bypass spellings the existing hook tests cover.
SEC-2: `aidlc ci` and `aidlc check` return the same verdict and findings on the recorded fixtures (pass, each failing gate, onboarding).
SEC-3: no code on a gate's decision path (the hooks, `gates.py`, the config trust-ref logic) is removed unless its removal leaves SEC-1 and SEC-2 identical and the commit says why it was dead.

## Acceptance Criteria
- [ ] SLM-1: The pinned suite (fast tier, every existing test) passes after the change. Test: `tests/junit_runner.py` over `tests/` (`test_slm_1_existing_suite_names_are_all_still_present` also asserts no test function of the base is missing, so none was deleted).
- [ ] SLM-2: For a fixed set of CLI invocations (every subcommand, `--help`, `status`, `check`, `verify`, `ci`, `config init` over fixture repositories), stdout, stderr, exit code and the files written are identical to those recorded from the unmodified base. Test: `tests/test_slim_golden.py::test_slm_2_cli_matches_recording`, golden recorded from the base before any deletion.
- [ ] SLM-3: Every hook gives the recorded decision and message for the recorded payloads (SEC-1). Test: `tests/test_slim_golden.py::test_slm_3_hooks_match_recording`.
- [ ] SLM-4: `aidlc ci` and `aidlc check` give the recorded verdict and findings on the recorded fixtures (SEC-2). Test: `tests/test_slim_golden.py::test_slm_4_gates_match_recording`.
- [ ] SLM-5: The public surface is unchanged: the subcommands and flags of `aidlc`, the hooks of `hooks.json`, the skills, agents and config fields equal the base's list. Test: `tests/test_slim_golden.py::test_slm_5_public_surface_unchanged`; `python3 tools/check-setup.py` passes.
- [ ] SLM-6: The line count of `plugins/` plus `tools/` Python is below 4606, and the integrate report lists, per deletion class, the lines removed and the proof that they were unreachable or duplicated. (Verify: check — `find plugins tools -name '*.py' -not -path '*/__pycache__/*' | xargs cat | wc -l`)
- [ ] SLM-7: Deletion stops when what remains is live: the report names the biggest remaining candidates and why each stays; no unit is removed only to reach a number. (Verify: manual — the reviewer reads the report)
- [ ] SLM-8: Rollback is a revert: each deletion class is its own commit and the PR is not squashed before the user reads it. (Verify: check — `git log --oneline origin/main..HEAD` shows one class per commit)

## Non-Goals
- Trimming `tests/`, `evals/`, Markdown skills, rules, references or docs.
- Changing a message, a format, a default or an error code, even a wrong one (it is a finding for later).
- The six unfinished specs of `feat/otel-harness-tracing` and the telemetry code that exists only on that branch.
- Merging, tagging or publishing a version: those need the user's words.
