---
name: plan
description: "Stage 2: write plan.md (approach, trade-offs) and tasks.md for a specified spec. Runs only when the user asked for the plan stage or /aegisops-harness:aidlc runs it."
argument-hint: "[spec slug]"
---

# Stage 2: plan

## Inputs

Write out `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/aidlc.py"` for every `aidlc` call. A command stored in a shell variable can fail in zsh.

A fix (`/aegisops-harness:fix`) writes no plan. Start with a `specified` spec. Use its slug or folder for `<f>`.

## Steps

1. **Write `plan.md`.** Read `.claude/rules/` and inspect how the existing code handles each concern in `spec.md`. Check the patterns, files and tests.
   - Use the format below. Explain each real alternative and why you rejected it. Leave implementation code for Execute.
2. **tasks.md.** Atomic tasks, one agent session each: a complete path through the layers it needs, demoable alone; prefactor first. The gate warns (split the task) when `Files:` spans more than 3 files across layers, or the title or a done check says "and" more than once.
   - `Blocked by:` only what really gates it.
   - `Covers:` every criterion except `Verify: none`. Checkboxes are objective done checks; `Test:` names a test or command; `Files:` what the task touches.
3. A task has no status: it is done when every done check is ticked (the book's "Done when"). When the plan is redone after `aidlc advance <f> proposed --back` (see `execute` step 6), keep the tasks whose checks are ticked and change only what the amended spec needs. `aidlc check <f> --to planned` lists what is missing (the approval last).
4. **Readiness review. Only on delegated input** (the request hands the decisions over: "do not ask", "end to end"; step 5 records `--delegated`). Otherwise skip it: the user's own plan review at the approval stop is the book's check. Before that stop, dispatch one `aegisops-harness:code-reviewer` in the foreground with `mode: readiness` and the spec folder.
   - It judges what the gate cannot: criteria that can be decided, a plan that fits the code, tasks that prove it. Fix each blocker (a spec flaw goes in the report), re-dispatch once, and report what stays open. Its reply is not written to review.md.
5. **Approval stop, in rounds**, alone or inside `/aegisops-harness:aidlc`.
   - One `AskUserQuestion` call of up to 4 questions per round. Ask one per unresolved trade-off, risk or oversized task. Put the recommended option first and label it `(Recommended)`.
   - Revise plan.md and tasks.md after each answer. Repeat until 99% sure later stages can finish without more questions. End when a round reveals nothing new.

   **Confidence, each item yes (a no is a question):**
   - every task has a done check naming a test and fits one session;
   - every trade-off without a clear winner is decided;
   - the files to change exist, or are new on purpose;
   - the pinned verify command can run here (database, Docker, credentials);
   - CI, migration order and flags for `integrate` are known.

   For each later stage, ask what it would have to ask, and ask it now.
<!-- host:plan-approval -->
   - Ask `Approve plan <f> as written?`. Apply their choices and run `aidlc approve <f> --plan` (their `Approve` answer or typed `/aegisops-harness:approve <f> --plan` lets it through).
   - Delegated input: `aidlc approve <f> --plan --delegated`.
   - After approval, run `aidlc advance <f> planned` and go on to execute.
<!-- /host -->

## Stop conditions

Resolve readiness blockers and wait for plan approval at step 5. Reopen the spec if the proposed approach would change its intent.

## Output

Leave `plan.md` and `tasks.md` beside the spec. Report the `planned` gate result and any unresolved findings.

Next: `/aegisops-harness:execute`.

### Format

```markdown
# PLAN: Refunds

## Approach
One refund service behind the console.

## Trade-offs
- Console vs batch job: a batch pays out unseen.

## Files Affected
- src/refunds/model.py (new), src/refunds/api.py

## Sequencing
Model and guard first (T1), then the endpoint (T2).
```

tasks.md, one task per agent session, each with an objective done check:

```markdown
## T1: Full refund of a captured payment
Blocked by: none
Covers: RFD-1, RFD-2
- [ ] A full refund returns REFUNDED and writes one ledger entry
- [ ] An amount above the capture returns REFUND_EXCEEDS_CAPTURE
Test: npm test -- refunds
Files: src/refunds/**
```

- Tick each task check only when a test proves it. The engine ticks test acceptance criteria at `verified`.
- Narrow `Test:` to the task's red and green runs. A full tier command from `.aidlc.json` triggers a warning.
- `Covers:` accepts IDs and ranges such as `RFD-3..RFD-6`.

### Optional files

Keep `risks.md`, `rollback.md` and `adr.md` beside the plan when needed. For a hard-to-reverse choice such as a persistence strategy, draft the decision, alternatives and reason in `adr.md`, one line each. `learn` promotes it to `docs/adr/` after merge. Keep smaller decisions in Trade-offs.
