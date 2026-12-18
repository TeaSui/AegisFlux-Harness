---
name: approve
description: Record the user's sign-off on a spec, or with --plan on its plan. Runs only on the user's own $approve; the model never invokes it.
argument-hint: "<spec slug> [--plan]"
---

# Approve

## Inputs

`$ARGUMENTS` names one spec slug. Add `--plan` to approve its plan. The user must identify the exact document being approved.

## Steps

1. For a known slug, run `python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/aidlc.py" approve <slug> [--plan]` before other commands. The hook checks the latest user command.
2. Run `aidlc advance <slug> specified` for a spec or `aidlc advance <slug> planned` for a plan. Skip this step for a Learn amendment at `integrated`.
3. Address gate findings. Changes to approved text require a new approval.

## Stop conditions

If the slug is absent or unknown, list candidates at `proposed` for a spec, `specified` for a plan or `integrated` for an amendment. Stop without recording approval.

Require the user’s standalone `$approve <slug> [--plan]` prompt. The intent is single-use and expires in five minutes. Stop if the hook cannot confirm it. The user can also record approval directly in their terminal.

## Output

Report who approved which document and when. Resume a waiting `$aidlc` run or name the next command.
