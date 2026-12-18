---
name: execute
description: "Stage 3: execute a planned spec's tasks test-first, each done when its done checks are ticked. Runs only when the user asked for the execute stage or /aegisops-harness:aidlc runs it."
argument-hint: "[spec slug]"
---

# Stage 3: execute

## Inputs

Write out `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/aidlc.py"` for every `aidlc` call. A command stored in a shell variable can fail in zsh.

Use the spec folder or slug for `<f>`. Resuming: read `tasks.md` and `git log`; never redo a task whose done checks are all ticked.

## Steps

1. `aidlc status`: the spec is `planned` (else run the missing stage). Work on a feature branch (`git switch -c feat/<slug>`), then `aidlc advance <f> executing`.
<!-- host:tasks -->
2. **Show the work.** One `TaskCreate` per task of `tasks.md`, named `Execute · T<n>: <title>`, added beside the stage task of `aidlc` and never in its place (run alone, there is no stage task); `TaskUpdate` to `in_progress` when you start it, `completed` when all its done checks are ticked.
<!-- /host -->
   - Run long commands in the foreground with the Bash timeout raised (up to 600000 ms); `Monitor` only past 10 minutes, after saying what you wait for.
3. **Work one task at a time** in this session (`aidlc next <f>` lists what is ready):
   - Invoke `aegisops-harness:test-driven-development`.
   - Write the failing test named with the criterion ID it proves. The engine finds the ID as the token `RFD-1` in the test's text, or as an identifier `test_rfd_1_…`:
     - Java `@DisplayName("RFD-1 …")`
     - JS `it('RFD-1 …')`
     - Go `t.Run("RFD-1 …", …)` or `TestRFD_1_…`
     - Rust `fn test_rfd_1_…` (inline `#[cfg(test)]` counts)
     - PHP `test_rfd_1_…`, never `testRfd1`
     - Python `test_rfd_1_…`.
   - Run it with the task's `Test:` command (narrowed to the new test, never the full suite), see it fail for the expected reason, make it pass, run it again green, refactor. The code follows `.claude/rules/`. The full suite runs once, at `verify`.
   - **No mutation testing here**, by a tool or by hand (no `sed` flip of the code to see a test go red): it is the slow tier of `.aidlc.json` and runs once, at `verify`. A test that cannot go red because the behavior already exists: show it failing against the code as it was before the change (`${CLAUDE_PLUGIN_ROOT}/references/tdd-edge-cases.md`), or say it is a gap.
   - Tick each done check (`- [ ]` to `- [x]`) once a test shows it. The task is done when all its checks are ticked; `aidlc next <f>` lists the next.
   - Commit after each task. Never tick the spec's acceptance criteria: the engine does at `advance ... verified`.
4. **Subagents** only for read-heavy or independent work (a wide search, a lookup). You read what they return and check the diff; never delegate the decision of what to build.
5. **Stop and ask** in the cases of the `stop-and-ask` rule (show the diff, wait). A failure you cannot explain: reproduce it and trace it to its source before changing code.
6. **Never edit spec.md or plan.md in place.** A blocker you cannot resolve: stop and report what you tried. A spec that is itself wrong (a criterion that cannot hold, a constraint the code contradicts): with the user's agreement follow `${CLAUDE_PLUGIN_ROOT}/references/amend-spec.md` (`aidlc advance <f> proposed --back --reason "<why>"`, amend, approve, re-plan).
   - A routine choice no criterion fixes, an assumption you work under, or unexpected code: decide, and put the choice and its reason in that task's commit message (one or two lines); the PR body and `learn.md` draw on them.
7. **Commit** with a plain `git add <paths>`. When git ignores `docs/` (a global `docs/*`), `git add -f docs/specs/<slug>` for the spec folder only; never `-f` on code paths, it pulls in ignored files such as bytecode.

## Stop conditions

Follow `stop-and-ask` at step 5. Pause on a blocked task or an invalid spec before taking the amendment path in step 6.

## Output

Done: every done check of every task ticked, code committed. Next: `/aegisops-harness:verify`.
