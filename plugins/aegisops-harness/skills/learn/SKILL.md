---
name: learn
description: "Stage 6: after the merge, five answers in learn.md and the spec amended. Runs only when the user asked for the learn stage or /aegisops-harness:aidlc runs it."
argument-hint: "[spec slug]"
---

# Stage 6: learn

## Inputs

Write out `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/aidlc.py"` for every `aidlc` call. A command stored in a shell variable can fail in zsh.

Use the spec folder or slug for `<f>`. Read the merged PR, task commits and any `adr.md` draft on the target branch.

## Steps

### 1. Spec stage

1. The spec is `integrated` and its PR merged. Work on the target branch, never in an implementation worktree.
2. **Write `learn.md`**: five one-line answers, each starting with its label. Read the task commit messages (`git log`) for what the build decided or surprised you with.
   - `Spec:` was it accurate? What changed during the build (an amendment is step 3).
   - `Plan:` did it miss a trade-off?
   - `Checks:` were any done checks wrong?
   - `Rules:` is a rule, skill or test worth capturing (a lesson for `.claude/rules/`, with its why)?
   - `Next:` what scope exceeds this cycle, as the next spec's slug?

   A defect that escaped becomes a regression test (`/aegisops-harness:fix`), not a note. "Nothing" is an answer when it says why.
3. **A yes to `Spec:` or `Plan:` amends `spec.md` or `plan.md`** (the implementation showed what they missed). Ask `Approve spec <slug> as amended?` (or `Approve plan …`), then `aidlc approve <f>` (`--plan` for the plan) records it again, with no stage change. The `spec-guard` hook lets this edit through at `integrated`.
4. **Rules.** A lesson that should bind the next feature goes into `.claude/rules/conventions.md` or `incidents.md` of the repository (`aidlc rules init` makes them), in the rule's shape: what to do, why, what instead. Ask first: the rules are the team's.
5. **ADR** (the only stage that writes it; ask first, most features need none).
   - Check the plan's `adr.md` draft and task commits for a hard-to-reverse trade-off that would surprise a new reader. Keep smaller choices in the commit message.
   - Write `docs/adr/NNNN-<slug>.md` at the owning scope with Context, Decision, Alternatives and Consequences. Link it from `spec.md`. Future changes supersede it with a new ADR.
6. **Promote the docs:** `/aegisops-harness:upgrade-service-docs <service> <feature>` folds the verified behavior into the living docs, refreshes the `AGENTS.md` index (the next session's first read) and records `docs_promoted:` on the spec. A service with no living docs says so in `Next:`.
7. `aidlc advance <f> learned` (`aidlc check <f> --to learned` says why not). Commit `learn.md`, the amendments, and any ADR.

### 2. Without a spec (`/aegisops-harness:fix`)

The regression test is the lesson. A rule worth capturing goes to `.claude/rules/` as in step 4.

## Stop conditions

Wait for the merge. Obtain approval for amendments and ask before changing team rules or promoting an ADR.

## Output

For a spec, report the five answers in `learn.md`, any amendments, promoted docs and the `learned` gate result. For a fix, identify the regression test.

### Format

```markdown
## Learn
- Spec: accurate; RFD-3 gained a 1-minute bound in review (amended, approved again).
- Plan: missed that the ledger write needs its own transaction.
- Checks: none wrong.
- Rules: added the ledger service requirement to the team's conventions.
- Next: partial refunds, as spec `partial-refunds`.
```

`aidlc advance <f> learned` needs the five labelled answers, each with a word of substance; it warns when `docs_promoted:` is not set. It does not re-run the earlier gates: the PR is merged and its CI is gone.
