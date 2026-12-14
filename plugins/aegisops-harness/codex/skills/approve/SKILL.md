---
name: approve
description: Record the user's sign-off on a spec, or with --plan on its plan. Runs only on the user's own $approve; the model never invokes it.
argument-hint: "<spec slug> [--plan]"
---

# Approve

The user typed this command: that is their approval of what `$ARGUMENTS` names, as it is now. Nothing else approves except the user's own answer `Approve ...` to the approval question of the spec or plan stop (`Approve spec|plan <slug> as written?`): not an "ok" in chat, not your reading of the conversation. The hook refuses `aidlc approve` to the model otherwise; `--delegated` only when the request handed the decisions over.

1. No slug, or one `aidlc status` does not know → list the specs at `proposed` (spec) or `specified` (`--plan`), or `integrated` (an amendment in `learn`), and stop.
2. `python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/aidlc.py" approve <slug> [--plan]` now, before other commands: `hooks/integrate-gate.py` lets it through because the user's command is the latest in the session.
3. Report who and when. Then `advance <slug> specified` (spec) or `planned` (`--plan`); at `integrated` (the amendment of `learn` step 3) record the approval and advance nothing; fix what the gate lists (a fix that changes what was approved needs a new approval). If a `$aidlc` run was waiting, continue it; else name the next command.
