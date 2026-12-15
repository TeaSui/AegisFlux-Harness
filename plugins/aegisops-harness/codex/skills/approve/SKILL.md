---
name: approve
description: Record the user's sign-off on a spec, or with --plan on its plan. Runs only on the user's own $approve; the model never invokes it.
argument-hint: "<spec slug> [--plan]"
---

# Approve

Require the user’s standalone plain-text `$approve <slug>` or `$approve <slug> --plan` prompt. A question response cannot create a Codex hook intent. If unavailable, the operator can run the approval command directly in their own terminal.

1. No slug, or one `aidlc status` does not know → list the specs at `proposed` (spec) or `specified` (`--plan`), or `integrated` (an amendment in `learn`), and stop.
2. `python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/aidlc.py" approve <slug> [--plan]` now, before other commands: `hooks/integrate-gate.py` lets it through because the user's command is the latest in the session.
3. Report who and when. Then `advance <slug> specified` (spec) or `planned` (`--plan`); at `integrated` (the amendment of `learn` step 3) record the approval and advance nothing; fix what the gate lists (a fix that changes what was approved needs a new approval). If a `$aidlc` run was waiting, continue it; else name the next command.
