---
name: specify
description: "Stage 1: write docs/specs/<feature>/spec.md (goal, criteria, security constraints) and get it approved. Runs only when the user asked for the specify stage or /aegisops-harness:aidlc runs it."
argument-hint: "[feature request | pasted spec]"
---

# Stage 1: specify

## Inputs

Write out `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/aidlc.py"` for every `aidlc` call. A command stored in a shell variable can fail in zsh.

Use `$ARGUMENTS` or the request in the conversation. A spec says what we build, what must not break and what done looks like: one to three pages, no technology choices, file paths or code (except what an interface fixes). Read `.claude/rules/` first (`aidlc rules init` writes it when missing): its rules and incidents are Constraints.

## Steps

1. **Identify interfaces.** List every HTTP or RPC API, event and shared schema the request provides or consumes.
   - Find contracts in the repository, linked sources or Atlassian Rovo (search, then fetch). Record each interface and source once under Context.
   - Use step 3 to resolve missing endpoints, paths, topics and fields. Stop until the source and contract are clear.
2. **Folder.** `aidlc init <feature> --key <KEY>` (kebab-case slug; 2-6 capitals unused by other specs). README `security:` is `required`, or `not-applicable — <reason>` when no trust boundary is touched (PII, auth, money, a new external surface or vendor, a secret path).
3. **Interview, then draft.** `aidlc init` leaves a spec skeleton: draft nothing until the rounds end.
   - A pasted spec in the template is saved as it is once its gaps are closed; the confidence check still runs on it, with rounds only for the gaps it shows.
   - Delegated input ("do not ask", "end to end") skips the rounds: each `no` below becomes an `Assumption:`.
   - Otherwise read the code and docs, list the open questions (goal, trade-offs, edge cases, failure modes, concurrency, constraints, non-goals) and answer each from files, then Rovo. Ask the user the rest in rounds: one `AskUserQuestion` call of up to 4 questions, one per concern, the recommended option first, labelled `(Recommended)`.
     Repeat until you are 99% sure every later stage can finish without asking the user; a round with nothing new ends the loop.

   **Confidence, each item yes from the files and answers (a no is a question):**
   - every criterion is testable alone and names its test or check;
   - every interface has a source contract, and every value a call needs (host or config property, auth, timeout) is known;
   - every config key, flag, message or notification that execute or integrate needs is decided;
   - every failure path, concurrency case and rollback is decided;
   - every risk, money or regulatory rule has an owner's answer, and the security controls are decided.

   For each later stage, ask what it would have to ask, and ask it now.
   Then draft. What the user left to you, or no file settles, is `Assumption: <it> (source: <where> | no source)` under Context. Anything you add that the request did not say (assumption, Non-Goal, constraint) carries `(added)`: a review may not use it to clear a finding.
   - Sections: Goal (1-2 sentences), Context, Constraints (`### Security` for a trust boundary), Acceptance Criteria (`- [ ] KEY-n: … Test: <class, command or check>`; `(Verify: check|manual|none — <reason>)` where a test cannot prove it), Non-Goals.
   - A risky change (money, data, security, external integration) adds failure-mode, concurrency, observability and rollback criteria.
4. **Security.** On a trust boundary write `### Security` under Constraints: assets, threats, and numbered testable controls (`SEC-1`, `SEC-2`, …) that say what must be true. The reviewer walks `references/security-review/checklist.md` against them. A choice you cannot settle from the files is a question in step 3.
5. **Approval stop**, alone or inside `/aegisops-harness:aidlc`. A change the user asks for here is one more round.
<!-- host:spec-approval -->
   - Ask `Approve spec <feature> as written?`. Apply their choices and run `aidlc approve <feature>` (their `Approve` answer or typed `/aegisops-harness:approve <feature>` lets it through; nothing else records it).
   - Delegated input: `aidlc approve <feature> --delegated`.
   - After approval, run `aidlc advance <feature> specified` and fix what the gate lists. Editing an approved spec goes back through approval.
<!-- /host -->

## Stop conditions

Wait for missing interface contracts at step 1 and approval at step 5. Return to the questions if an answer changes the scope.

## Output

Leave `README.md` and `spec.md` under `docs/specs/<slug>/`. Report assumptions and the `specified` gate result.

Next: `/aegisops-harness:plan`.

### Format

Spec folder: `README.md` (state), `spec.md`, `plan.md`, `tasks.md`, `review.md`, `integrate.md`, `learn.md`; `risks.md`, `rollback.md`, `adr.md` are optional. README frontmatter:

```yaml
---
status: proposed
key: RFD                # 2-6 capitals, unique per repository; criterion n is RFD-n
branch: feat/refunds    # written by `aidlc advance executing`
security: required      # or: not-applicable — <reason>
approved_by: <name> (<date>)        # `aidlc approve`; or: <name> (delegated in request)
plan_approved_by: <name> (<date>)   # `aidlc approve --plan`
---
```

```markdown
# SPEC: Refunds

## Goal
A support agent refunds a captured payment in full, once, so the customer gets the money back.

## Context
- Assumption: one currency per payment (source: payments README)

## Constraints
- A refund never exceeds the captured amount.

### Security
Assets: payment amount. Threats: replayed refund, over-refund.
SEC-1: a refund carries an idempotency key. SEC-2: amount <= captured.

## Acceptance Criteria
- [ ] RFD-1: A full refund of a captured payment returns REFUNDED once; test_refund_full.
- [ ] RFD-2: An amount above the capture is rejected; test_refund_over_capture.
- [ ] RFD-3: A refund is visible within 1 minute. (Verify: check — k6 run load/refund-visibility.js)

## Non-Goals
- Partial refunds.
```

### Acceptance criteria

- Write one testable behavior per checkbox (`- [ ] KEY-n: …`) or numbered item (item n maps to KEY-n). Name its test or check.
- Verification defaults to `test`. For an exception, append `(Verify: check|manual|none — <reason>)`.
- For multiple test layers, `(Verify: test unit+feature)` requires a pass in each. Use `verify.layers` in `.aidlc.json` or propose missing layers using `${CLAUDE_PLUGIN_ROOT}/references/verify-config.md`.
- Leave every box open. The engine ticks `Verify: test` criteria at `advance ... verified`. Numbered criteria use JUnit evidence, the task's `Covers:` and its done check.
