---
name: aidlc
description: Run the whole backend lifecycle for one feature, from a request or a slug; no argument lists specs. Runs only when asked for by the user or by $aidlc.
argument-hint: "[feature request | pasted spec | spec slug]"
---

# Run the feature lifecycle

## Inputs

Write out `python3 "${AEGISOPS_HARNESS_PLUGIN_ROOT}/scripts/aidlc.py"` for every `aidlc` call. A command stored in a shell variable can fail in zsh.

Run every command yourself. Input: `$ARGUMENTS`. State is the spec folder; a resumed run reads `aidlc status`, `tasks.md` and `git log`.

## Steps

- **Empty:** `aidlc status` (one row per spec: stage, first blocker, next command) and stop.
- **A slug** `aidlc status` knows: resume at its stage. **Anything else:** a new feature, start at `specify`.

**Show progress.** Track each remaining stage in the session plan. Mark it complete only when its gate passes. Keep the Execute stage visible alongside its tasks.

Run long commands in the foreground with the command timeout raised (up to 600000 ms). Use a background run or foreground polling only when it can exceed 10 minutes: say what you start and wait for, and say when it finishes.

Invoke each stage's skill using the named Codex skill, follow it to its end, then go straight to the next row:

| Spec stage | Invoke (Codex skill) | Ends at |
|---|---|---|
| none, `proposed` | `$specify` | `specified` |
| `specified` | `$plan` (plan.md, tasks.md) | `planned` |
| `planned`, `executing` with open tasks | `$execute` | every task done |
| `executing`, all done | `$verify` (the suite, then the review) | `verified` |
| `verified` | `$integrate` | PR open, CI green, `integrated` |
| `integrated`, PR merged | `$learn` | `learned` |

### Resume or move back

`aidlc status` shows the stage for each spec. `aidlc check <f> --to <stage>` names what a gate lacks. Only `aidlc advance` moves README `status:`. `advance <f> <stage> --back --reason "…"` goes back (to `specified` or earlier it clears `plan_approved_by`, to `proposed` also `approved_by`).

## Stop conditions

1. **Two stops: the spec and the plan.** Use `specify` steps 3 and 5 and `plan` step 5. After plan approval, ask no other question on the normal path to `integrate`.
   - Wait for the user’s `$approve` prompt at each gate, including delegated requests.
2. **A missing contract:** `specify` step 1 asks in rounds until its source and fields are known. Stop BLOCKED until supplied; never assume an endpoint or field.
3. **Stop-and-ask:** the cases of the `stop-and-ask` rule, with the diff.
4. **Merge and deploy** need the user's words ("merge", "release", "deploy"). Otherwise stop with the PR open and `integrated`; once merged, `$aidlc <slug>` runs `learn`.

A failing gate is not a stop: fix what it names and rerun. Open questions are asked in the two stages above; what stays unanswered is an `Assumption:` line in spec.md Context; routine build choices go in the task's commit message.

## Output

Stage reached, PR link, assumptions and decisions, open risks, the Learn answers, next command.
