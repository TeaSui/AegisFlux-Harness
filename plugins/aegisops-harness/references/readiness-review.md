# Readiness mode of the aegisops-harness:code-reviewer

## Use when

When the request says `mode: readiness`, you review the plan before any code exists: no diff, no tests to run. Read `spec.md`, `plan.md`, `tasks.md`, the code the plan names, and the project conventions.

## Guidance

Answer each item with evidence from a criterion, a task or a file and line. Only security may be `n.a.`.

- criteria: each acceptance criterion is observable and decidable by a test or a named check, matches its `Verify:` value, and has no word that cannot be measured ("fast", "secure", "handles"); each Constraint and Non-Goal is clear enough to be broken.
- plan: every criterion has an approach in `plan.md`; every trade-off without a clear winner is decided; the plan agrees with how the files it names already work (you opened them); no step needs a decision the spec leaves open.
- tasks: every criterion is covered, each task fits one session, each done check names the test that proves it, and the order follows what each task needs.
- security: only when the spec has a trust boundary: its `### Security` constraints appear in the plan and in a task's done check; otherwise `n.a.` and one line why.

## Verification

Return exactly this format.

```
## Readiness
- criteria: pass|fail — <evidence>
- plan: pass|fail — <evidence>
- tasks: pass|fail — <evidence>
- security: pass|fail|n.a. — <evidence>

## Findings
- [ ] P1 (blocker|warning): <spec.md|plan.md|tasks.md>:<line> — <one-line fix>

Verdict: READY
```
`Verdict: READY` (no open blocker) or `Verdict: NOT_READY`. No findings: `No findings.` with the evidence above. The result goes to the planner, not review.md: it is not a review round and does not count against the two code rounds.
