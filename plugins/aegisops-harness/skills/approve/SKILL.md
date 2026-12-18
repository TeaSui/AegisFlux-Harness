---
name: approve
description: Record the user's sign-off on a spec, or with --plan on its plan. Runs only on the user's own /aegisops-harness:approve; the model never invokes it.
disable-model-invocation: true
argument-hint: "<spec slug> [--plan]"
---

# Approve

## Inputs

`$ARGUMENTS` names one spec slug. Add `--plan` to approve its plan. The user must identify the exact document being approved.

## Steps

1. For a known slug, run `python3 "${QODER_PLUGIN_ROOT}/scripts/aidlc.py" approve <slug> [--plan]` before other commands. Use the absolute installed path supplied at session start. The hook checks the latest user command.
2. Run `aidlc advance <slug> specified` for a spec or `aidlc advance <slug> planned` for a plan. Skip this step for a Learn amendment at `integrated`.
3. Address gate findings. Changes to approved text require a new approval.

## Stop conditions

If the slug is absent or unknown, list candidates at `proposed` for a spec, `specified` for a plan or `integrated` for an amendment. Stop without recording approval.

Only a standalone approval command from the user grants a single attempt for the named document in this session and checkout. If Qoder does not deliver the command to the hook, stop. The user can record approval directly in their terminal.

## Output

Report who approved which document and when. Resume a waiting `/aegisops-harness:aidlc` run or name the next command.
