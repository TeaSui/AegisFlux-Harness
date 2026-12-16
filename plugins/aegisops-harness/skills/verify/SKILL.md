---
name: verify
description: "Stage 4: the pinned suite traced to each criterion, then one fresh reviewer, two rounds at most. Runs only when the user asked for the verify stage or /aegisops-harness:aidlc runs it."
argument-hint: "[spec slug]"
---

# Stage 4: verify

`aidlc` = `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/aidlc.py"` (write it out in every Bash call: held in a shell variable it fails in zsh, which does not split `$A` into `python3` and the path), `<f>` = spec folder or slug. The book's Verify phase, both layers of ch. 8: deterministic gates first (hard stops; a failure goes back to Execute), then a fresh-context review.

## 1. Spec stage
1. The spec is `executing`, every task done, the code committed. Review scope is the diff against the default branch.
2. **Layer 1, green before any review.** `aidlc verify <f>` runs the pinned full suite once (the third and last test run; red and green ran only the new tests), shows each `Verify: test` criterion with its passing tests and the run's totals, and writes nothing.
   - A criterion with no passing test: write it test-first.
   - Tests that stay green without the change prove nothing: mutation testing is the slow tier of the pinned command, run here and nowhere else (never in `execute`), after the fast tier is green.
   - Integration or contract tests that need no new service: run them. One that needs a service you cannot start is BLOCKED, named in the report.
3. **The pinned command** is `.aidlc.json` on the default branch; you do not choose it. Its format, the JUnit report per stack and the guardrails: `${CLAUDE_PLUGIN_ROOT}/references/verify-config.md`. None yet: run `aidlc config init` with no flags. It reads the build and pins every kind of test it finds (for Gradle, each `Test` task); write it as it comes, never cut a test away; it installs the lint, mutation and secrets tools the build lacks (it edits `build.gradle` and runs `brew install`); when it fails because an install failed, fix the cause it prints (never reach for `--no-install` on your own) and run it again; commit, and name the file first in the report: a person must read it before the merge. One that exists is never edited by you (`hooks/config-guard.py`): a test task it misses is a finding for the user, not a change. Every tier and layer it names is run.
4. **Layer 2: dispatch one `aegisops-harness:code-reviewer`** in the foreground, fresh context, with the spec folder path, the diff command (`git diff <default>...HEAD`) and the round (1). It walks the checklist and returns findings in the format `agents/code-reviewer.md` fixes. Hand it no conclusion of yours. A review with no findings is accepted only when every checklist `pass` names its evidence (file:line or test); otherwise it goes back to the reviewer once for it. Never fill the evidence in yourself.
5. **Filter before fixing.** Read each finding against the code. Close a wrong one `cleared: <evidence>` (code, a test or the source ticket; never a Non-Goal or Assumption you wrote). A finding that says the code departs from the ticket, which you cannot disprove, is `deferred: <what the owner must decide>`: it warns now and blocks integrating until the line also says `resolved: <who decided what>`. Fix a real one test-first and close it `fixed: <commit or file:line>`. Do not fix what you have not confirmed.
6. **Write `review.md`** (format below): `round:`, the checklist as the reviewer returned it (security `n.a.` only when the diff touches no trust boundary, with the reason), every finding as a checkbox line, and `Verdict:`. Before the gate, tick by hand the `Verify: check|manual` criteria the reviewer confirmed (`- [ ]` to `- [x]`; the gate only warns for those left open). The engine ticks the `Verify: test` criteria. Never fix an unticked criterion by editing the spec text.
7. **Round 2 only if a blocker was fixed:** commit, `aidlc verify <f>` again, dispatch the reviewer on the fix diff with `round: 2`. Anything open after round 2 goes to the user as an open item, or `aidlc advance <f> executing --back --reason "<finding>"`. No third round.
8. **`aidlc advance <f> verified`.** It checks the files and `review.md` (four checklist items, no open blocker, `Verdict: APPROVE`, at most 2 rounds), runs the pinned suite once more (nothing stored is trusted) and needs a passing JUnit test per `Verify: test` criterion; then it ticks those criteria. `--back` to `executing` or earlier unticks them all. Fix what the gate lists. Leave `review.md` and README uncommitted for `/aegisops-harness:integrate`.
9. Run long commands in the foreground with the Bash timeout raised (up to 600000 ms); a background run or `Monitor` only past 10 minutes, after saying what you wait for.

Next: `/aegisops-harness:integrate`.

## 2. Without a spec (`/aegisops-harness:fix`)
Run the full suite and read exit code and counts; the regression test was seen failing before the fix. Then dispatch `aegisops-harness:code-reviewer` once on the diff (checklist item acceptance = the bug and its regression test); filter, fix or clear each finding as above, one re-review of the fix diff at most. Open blockers go to the user.

## 3. Review comments that arrive later
Verify each comment against the code before acting. A wrong one gets a reasoned reply; a right one gets a failing test, the fix, then re-verify. Never agree to be agreeable.

## Format: `review.md`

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
