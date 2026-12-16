---
name: integrate
description: "Stage 5: open the PR, wait for CI, write integrate.md with GO or NO-GO; merge on request. Runs only when the user asked for the integrate stage or /aegisops-harness:aidlc runs it."
---

# Stage 5: integrate

`aidlc` = `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/aidlc.py"` (write it out in every Bash call: held in a shell variable it fails in zsh, which does not split `$A` into `python3` and the path), `pr` = `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/pr.py"` (GitHub through `gh`, Bitbucket Cloud through its API; `pr auth` says whether this session can open PRs). The book's Integrate phase: verified code becomes a PR that a person reads with the spec in hand, then merges. Merge and deploy only on the user's words ("merge", "release", "deploy"); otherwise stop after step 4.

## 1. Spec stage
1. **PR.** Spec at `verified`. Push, then `pr create --title … --body-file <file>`. The body has: summary; links to the spec and `review.md`; which acceptance criterion each change satisfies; assumptions and decisions (spec Context, the task commit messages); what a human should read first. `pr create` failing (push refused, no credentials) is BLOCKED: quote the error, name the fix, hand over the description.
2. **CI.** `pr checks <pr> --watch` (exit 0 green, 1 failed, 8 pending, 2 none). `aidlc ci` is one of the checks when the repository runs it. Red is NO-GO unless unrelated and flaky: rerun once and note it. No result at all is BLOCKED unless `.aidlc.json` on the default branch waives CI; never add that waiver yourself.
3. **integrate.md:** `decision: GO` only if CI is green and no blocker remains; `## Checks` (CI line with its source, migrations and their order, flags); `## Rollback` (concrete steps, plus any data step); `## Post-release verification` (command, signal, pass condition).
4. `aidlc advance <f> integrated` (`aidlc check <f> --to integrated` says why not). Commit and push integrate.md and the stage.
5. **Human review, then merge**, on request: the person reads the diff with the spec, then `pr merge <pr> --strategy squash` once they say so (the integrate gate hook blocks until `integrated` passes). What they reject goes back to `specify` when the intent was wrong, to `plan` when the approach was, else to `execute` (`aidlc advance <f> <stage> --back --reason "<why>"`). Release through the project's deploy path, run each post-release check and append the results under `## Post-release verification`. On failure, tell the user what failed and the rollback; roll back production only on their word, then add a regression test.

**NO-GO** (red CI, a blocker, a conflict needing code): `decision: NO-GO` with the reason, `aidlc advance <f> executing --back --reason "<why>"`, fix through execute and verify, return here.

Next: `/aegisops-harness:learn`, after the merge.

## 2. Without a spec (`/aegisops-harness:fix`)
Push the branch and `pr create`. The body lists the root cause, the regression test (failing, then passing), the review outcome, and for a trust-boundary touch the threats checked. Wait for CI. Merge only on the user's words.

## Format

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
