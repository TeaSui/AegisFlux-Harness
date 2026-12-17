---
name: fix
description: "Fix a backend bug or small change that needs no spec: root cause, failing test, fix, verify, one review, PR. A feature goes to /aegisops-harness:aidlc."
argument-hint: "<bug, failing test or small change>"
---

# Fix a bug or small defect

## Inputs

Input: `$ARGUMENTS`. Invoke each skill named below when you reach its step.

## Steps

1. **Scope.** Stop and name `/aegisops-harness:aidlc` (one line, why) when the change adds an endpoint, event, schema, migration or dependency, needs more than one acceptance criterion, or makes a new decision at a trust boundary (PII, auth, money, a new external surface or vendor).
   - A change to an already-decided trust-boundary path is allowed if it is at most 30 production lines in 3 files and an existing security decision covers it (cite it).
   - Before the first edit on that path, write 3-6 lines of assets, threats and controls, test the security behaviour, and list the threats in the PR.
2. **Root cause** (a bug or failing test): reproduce it first, read the whole error and trace it to its source before changing anything; fix the cause, not the symptom.
3. **Test first:** invoke the skill `aegisops-harness:test-driven-development`. The regression test fails for the expected reason before the fix and passes after. Every escaped defect leaves one.
4. **Verify:** invoke the skill `aegisops-harness:verify`, §2 (the full suite, then one review).
5. **Deliver:** invoke the skill `aegisops-harness:integrate`, §2.

## Stop conditions

Stop and ask in the cases of the `stop-and-ask` rule.

## Output

Report the root cause, the failing and passing regression runs, the review outcome and the PR link.
