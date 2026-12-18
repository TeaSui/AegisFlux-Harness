---
name: integrate
description: "Stage 5: open the PR, wait for CI, write integrate.md with GO or NO-GO; merge on request. Runs only when the user asked for the integrate stage or /aegisops-harness:aidlc runs it."
argument-hint: "[spec slug]"
---

# Stage 5: integrate

## Inputs

Write out `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/aidlc.py"` for every `aidlc` call. A command stored in a shell variable can fail in zsh.

For `pr`, write out `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/pr.py"` (GitHub through `gh`, Bitbucket Cloud through its API; `pr auth` says whether this session can open PRs).

Use the verified spec slug or folder for `<f>`. For a fix, use the branch and regression evidence.

## Steps

### 1. Spec stage

1. **PR.** With the spec at `verified`, commit its `review.md`, updated `README.md` and checked `spec.md` together. Inspect the committed files for every spec bound to the branch. Push that commit, then run `pr create --title … --body-file <file>` or update the existing PR.
   - Summarize the change and link the spec and `review.md`. Map changes to acceptance criteria.
   - Include assumptions and decisions from the spec and task commits. Point the reviewer to the most important files.
   - If the push or PR fails, report BLOCKED with the error, remedy and prepared description.
2. **CI.** `pr checks <pr> --watch` (exit 0 green, 1 failed, 8 pending, 2 none). `aidlc ci` is one of the checks when the repository runs it.
   - Red is NO-GO unless unrelated and flaky: rerun once and note it.
   - No result at all is BLOCKED unless `.aidlc.json` on the default branch waives CI; never add that waiver yourself.
3. **integrate.md:** `decision: GO` only if CI is green and no blocker remains; `## Checks` (CI line with its source, migrations and their order, flags); `## Rollback` (concrete steps, plus any data step); `## Post-release verification` (command, signal, pass condition).
4. `aidlc advance <f> integrated` (`aidlc check <f> --to integrated` says why not). Commit and push integrate.md and the stage.
5. **Human review, then merge**, on request: the person reads the diff with the spec, then `pr merge <pr> --strategy squash` once they say so (the integrate gate hook blocks until `integrated` passes).
   - What they reject goes back to `specify` when the intent was wrong, to `plan` when the approach was, else to `execute` (`aidlc advance <f> <stage> --back --reason "<why>"`).
   - Release through the project's deploy path, run each post-release check and append the results under `## Post-release verification`. On failure, tell the user what failed and the rollback; roll back production only on their word, then add a regression test.

### 2. Without a spec (`/aegisops-harness:fix`)

Push the branch and `pr create`. The body lists the root cause, the regression test (failing, then passing), the review outcome, and for a trust-boundary touch the threats checked. Wait for CI. Merge only on the user's words.

## Stop conditions

**NO-GO** (red CI, a blocker, a conflict needing code): `decision: NO-GO` with the reason, `aidlc advance <f> executing --back --reason "<why>"`, fix through execute and verify, return here.

Stop after step 4 unless the user requests the merge. Release, deploy and production rollback each require their explicit instruction.

## Output

Report the PR link, CI outcome, decision and blockers. For a spec, commit `integrate.md` with the gate result.

Next: `/aegisops-harness:learn`, after the merge.

### Format

```markdown
---
decision: GO
---
## Checks
- CI: green

## Rollback
Revert the merge commit; no migration.

## Post-release verification
Smoke test the refund endpoint.
```

`aidlc advance <f> integrated` needs `decision: GO`, Rollback and Post-release verification filled, and CI green according to the provider (`pr checks`). `hooks/integrate-gate.py` blocks a merge on a spec-bound branch until the `integrated` gate passes.
