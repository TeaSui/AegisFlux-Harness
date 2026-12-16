---
name: plan
description: "Stage 2: write plan.md (approach, trade-offs) and tasks.md for a specified spec. Runs only when the user asked for the plan stage or /aegisops-harness:aidlc runs it."
---

# Stage 2: plan

`aidlc` = `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/aidlc.py"` (write it out in every Bash call: held in a shell variable it fails in zsh, which does not split `$A` into `python3` and the path). A fix (`/aegisops-harness:fix`) writes no plan.

1. **plan.md** from spec.md, after reading how the existing code handles each concern the spec raises (its patterns, files and tests) and `.claude/rules/`. No implementation code. Sections: `## Approach`; `## Trade-offs` (the most valuable part: each real alternative and why not); `## Files Affected`; `## Sequencing`.
2. **tasks.md.** Atomic tasks, one agent session each: a complete path through the layers it needs, demoable alone; prefactor first. The gate warns (split the task) when `Files:` spans more than 3 files across layers, or the title or a done check says "and" more than once. `Blocked by:` only what really gates it. `Covers:` every criterion except `Verify: none`. Checkboxes are objective done checks; `Test:` names a test or command; `Files:` what the task touches.
3. A task has no status: it is done when every done check is ticked (the book's "Done when"). When the plan is redone after `aidlc advance <f> proposed --back` (see `execute` step 6), keep the tasks whose checks are ticked and change only what the amended spec needs. `aidlc check <f> --to planned` lists what is missing (the approval last).
4. **Readiness review. Only on delegated input** (the request hands the decisions over: "do not ask", "end to end"; step 5 records `--delegated`). Otherwise skip it: the user's own plan review at the approval stop is the book's check. Before that stop, dispatch one `aegisops-harness:code-reviewer` in the foreground with `mode: readiness` and the spec folder. It judges what the gate cannot: criteria that can be decided, a plan that fits the code, tasks that prove it. Fix each blocker (a spec flaw goes in the report), re-dispatch once, and report what stays open. Its reply is not written to review.md.
5. **Approval stop, in rounds**, alone or inside `/aegisops-harness:aidlc`. One `AskUserQuestion` call of up to 4 questions per round, one per concern (a trade-off with no clear winner, a risk, a task too large), the recommended option first, labelled `(Recommended)`. Revise plan.md and tasks.md after each answer and check again. Repeat until you are 99% sure every later stage can finish without asking the user; a round with nothing new ends the loop.
   **Confidence, each item yes (a no is a question):**
   - every task has a done check naming a test and fits one session;
   - every trade-off without a clear winner is decided;
   - the files to change exist, or are new on purpose;
   - the pinned verify command can run here (database, Docker, credentials);
   - CI, migration order and flags for `integrate` are known.

   For each later stage, ask what it would have to ask, and ask it now. Then `Approve plan <f> as written?`, apply their choices, `aidlc approve <f> --plan` (their `Approve` answer or typed `/aegisops-harness:approve <f> --plan` lets it through). Delegated input: `aidlc approve <f> --plan --delegated`. Then `aidlc advance <f> planned` and go on to execute.

Next: `/aegisops-harness:execute`.

## Format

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

Tick each check once a test shows it; the spec's acceptance criteria are ticked by the engine at `verified`, never by hand before. `Test:` is a command narrowed to the task's tests, run for red and green (the gate warns when it is a tier's full command in `.aidlc.json`). `Covers:` takes IDs and ranges (`RFD-3..RFD-6`). `risks.md`, `rollback.md`, `adr.md` are optional beside the plan. Write `adr.md` at planning, while the reason is fresh, when the plan makes a decision that will constrain later choices and is hard to reverse (a persistence strategy, build vs adopt a library): the decision, the alternatives, the reason, one line each. `learn` promotes it to `docs/adr/` after the merge; a smaller decision is a line in Trade-offs.
