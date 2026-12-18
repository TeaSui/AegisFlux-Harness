---
name: verify
description: "Stage 4: the pinned suite traced to each criterion, then one fresh reviewer, two rounds at most. Runs only when the user asked for the verify stage or $aidlc runs it."
argument-hint: "[spec slug]"
---

# Stage 4: verify

## Inputs

Write out `python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/aidlc.py"` for every `aidlc` call. A command stored in a shell variable can fail in zsh.

Use the spec folder or slug for `<f>`. Use the committed diff, the pinned suite and the project rules. For a fix, start at §2.

## Steps

### 1. Spec stage

1. The spec is `executing`, every task done, the code committed. Review scope is the diff against the default branch.
2. **Layer 1, green before any review.** `aidlc verify <f>` runs the pinned full suite once (the third and last test run; red and green ran only the new tests), shows each `Verify: test` criterion with its passing tests and the run's totals, and writes nothing.
   - A criterion with no passing test: write it test-first.
   - Tests that stay green without the change prove nothing: mutation testing is the slow tier of the pinned command, run here and nowhere else (never in `execute`), after the fast tier is green.
   - Integration or contract tests that need no new service: run them. One that needs a service you cannot start is BLOCKED, named in the report.
3. **Locate the pinned command.** Use `.aidlc.json` on the default branch. See `${AEGISOPS_HARNESS_PLUGIN_ROOT}/references/verify-config.md` for report paths and guardrails.
   - If missing, run `aidlc config init` with no flags. It detects the build and pins every Gradle `Test` task. It can edit `build.gradle` and run `brew install`. Explain changes before running. Fix a failed installation and retry. Never select `--no-install` yourself.
   - Commit the new configuration and name it first in the report for human review. Never edit an existing file (`hooks/config-guard.py`). Report missing test tasks to the user. Run every declared tier and layer.
4. **Layer 2.** Save `git rev-parse HEAD` as `<round-1-sha>`. Run `python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/codex-review.py" <slug> --base <default-branch-ref> --round 1` in a fresh read-only process.
   - Use the checklist and report format in `agents/code-reviewer.md`. Keep the reviewer independent of your conclusions.
   - A review with no findings is accepted only when every checklist `pass` names its evidence (file:line or test); otherwise it goes back to the reviewer once for it. Never fill the evidence in yourself.
5. **Filter before fixing.** Read each finding against the code.
   - Close a wrong one `cleared: <evidence>` (code, a test or the source ticket; never a Non-Goal or Assumption you wrote).
   - A finding that says the code departs from the ticket, which you cannot disprove, is `deferred: <what the owner must decide>`: it warns now and blocks integrating until the line also says `resolved: <who decided what>`.
   - Fix a real one test-first and close it `fixed: <commit or file:line>`. Do not fix what you have not confirmed.
6. **Write `review.md`** (format below): `round:`, the checklist as the reviewer returned it (security `n.a.` only when the diff touches no trust boundary, with the reason), every finding as a checkbox line, and `Verdict:`.
   - Before the gate, tick by hand the `Verify: check|manual` criteria the reviewer confirmed (`- [ ]` to `- [x]`; the gate only warns for those left open).
   - The engine ticks the `Verify: test` criteria. Never fix an unticked criterion by editing the spec text.
7. **Round 2 only if a blocker was fixed:** commit, `aidlc verify <f>` again, keep the outstanding findings in `review.md` and run `python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/codex-review.py" <slug> --base <round-1-sha> --round 2`. Anything open after round 2 goes to the user as an open item, or `aidlc advance <f> executing --back --reason "<finding>"`. No third round.
8. **Run `aidlc advance <f> verified`.**
   - The gate checks the artifacts, four checklist items, at most two review rounds, no open blocker and `Verdict: APPROVE`.
   - It reruns the suite, requires a passing JUnit test per `Verify: test` criterion and ticks those criteria. Moving `--back` to `executing` or earlier clears them.
   - Fix reported gaps. Hand off `review.md`, the updated `README.md` and the checked `spec.md` together for the verification commit in `$integrate`.
9. Run long commands in the foreground with the command timeout raised (up to 600000 ms); a background run or foreground polling only past 10 minutes, after saying what you wait for.

### 2. Without a spec (`$fix`)

Run the full suite and read exit code and counts; the regression test was seen failing before the fix. Then commit the fix and run `python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/codex-review.py" <slug> --mode fix --bug "<short non-sensitive summary>" --base <default-branch-ref>` with an unused slug in a fresh read-only process (checklist item acceptance = the bug and its regression test); filter, fix or clear each finding as above, one re-review of the fix diff at most. Open blockers go to the user.

### 3. Review comments that arrive later

Verify each comment against the code before acting. A wrong one gets a reasoned reply; a right one gets a failing test, the fix, then re-verify. Never agree to be agreeable.

## Stop conditions

Return a failed suite to Execute. Report missing evidence and unresolved blockers after the review limit. Never advance on a missing verdict.

## Output

Report test counts, evidence by criterion and the review verdict. For a spec, leave `review.md` and the `verified` status ready for integration.

Next: `$integrate`.

### Format: `review.md`

```markdown
---
round: 1
---
## Checklist
- acceptance: pass — every criterion walked against the diff
- standards: pass — no violation
- tests: pass — assert results, not mocks
- security: n.a. — the diff touches no trust boundary

## Findings
- [x] R1 (blocker): src/refunds/model.py:3 — over-capture accepted — fixed: guard added in 4f2a1c

Verdict: APPROVE
```

A finding is `- [ ] R<n> (blocker|warning|nit): file:line — one-line fix`; a closed one says `fixed:`, `cleared:` or `deferred:` (`resolved:` to integrate). The gate needs four checklist items (security may be `n.a.` with a reason), no open blocker, `Verdict: APPROVE`, at most 2 rounds.
