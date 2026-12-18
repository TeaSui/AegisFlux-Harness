---
name: approve
description: Record the user's sign-off on a spec, or with --plan on its plan. Runs only on the user's own /aegisops-harness:approve; the model never invokes it.
argument-hint: "<spec slug> [--plan]"
---

# Approve

## Inputs

`$ARGUMENTS` names one spec slug. Add `--plan` to approve its plan. The user must identify the exact document being approved.

## Steps

1. For a known slug, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/aidlc.py" approve <slug> [--plan]` before other commands. The hook checks the latest user command.
2. Run `aidlc advance <slug> specified` for a spec or `aidlc advance <slug> planned` for a plan. Skip this step for a Learn amendment at `integrated`.
3. Address gate findings. Changes to approved text require a new approval.

## Stop conditions

If the slug is absent or unknown, list candidates at `proposed` for a spec, `specified` for a plan or `integrated` for an amendment. Stop without recording approval.

<!-- host:intent -->
A casual "ok" does not authorize a change. The hook checks the user's own command or an explicit `Approve ...` answer to the approval question. Use `--delegated` only for a request that hands over the decisions.
<!-- /host -->

## Output

Report who approved which document and when. Resume a waiting `/aegisops-harness:aidlc` run or name the next command.
