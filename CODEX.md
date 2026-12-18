# Codex adapter

Codex packages the [shared skills](HOW-IT-WORKS.md#situation--command--what-it-loads) with Codex hook wiring. `plugins/aegisops-harness/scripts/build_codex_skills.py` generates the Codex instructions from the Claude skill sources. All three hosts use `plugins/aegisops-harness/scripts/aidlc.py` for the lifecycle and verification.

## Install the local plugin

Build the Codex marketplace from a committed revision into a new directory. Use the native bundle even if the portable marketplace is already installed. Codex CLI can resolve the portable manifest's default skill directory before the compatibility adapter. The bundle keeps the adapter manifest, generated skills, hooks and shared engine together. The source checkout and Claude package remain unchanged.

```sh
catalog="$HOME/.local/share/aegisops-harness/$(git rev-parse HEAD)"
python3 tools/package-codex.py "$catalog"
codex plugin marketplace add "$catalog"
codex plugin add aegisops-harness@aegisops-harness-local
```

Restart Codex, inspect the local installation and review the three hooks in `/hooks`. Verify the skill source ends in `codex/skills/aidlc/SKILL.md`. A different package with the same skill name can shadow it. To update, rebuild at the new revision and replace only the local marketplace installation. Recheck hook trust after every change.

The skill shell commands need the installed engine path. Set `AEGISOPS_HARNESS_PLUGIN_ROOT` to the absolute path of the `plugins/aegisops-harness` directory in your shell environment. For a checkout at `/work/aegisops-harness`, for example:

```sh
export AEGISOPS_HARNESS_PLUGIN_ROOT="/work/aegisops-harness/plugins/aegisops-harness"
```

Use `$aidlc`, `$specify`, `$plan`, `$execute`, `$verify`, `$integrate`, and `$learn` from Codex. The same engine commands are available directly:

```sh
python3 "$AEGISOPS_HARNESS_PLUGIN_ROOT/scripts/aidlc.py" status
python3 "$AEGISOPS_HARNESS_PLUGIN_ROOT/scripts/aidlc.py" verify FEATURE
python3 "$AEGISOPS_HARNESS_PLUGIN_ROOT/scripts/aidlc.py" ci
```

For project instructions and rules, run once in the target repository:

```sh
python3 "$AEGISOPS_HARNESS_PLUGIN_ROOT/scripts/aidlc.py" rules init --runtime codex
```

This writes rule copies to `.codex/rules/` and appends the full managed AegisOps rule section to `AGENTS.md`. `rules sync --runtime codex` refreshes the marked section and the plugin-owned `.codex/rules/aegisops-*.md` copies. It preserves content outside that section and team rule files such as `conventions.md`. Codex reads `AGENTS.md` automatically. It does not process Claude's `@AGENTS.md` import syntax.

## Security and approvals

Codex's bundled hooks use `UserPromptSubmit`, `Bash`, and `apply_patch` events and adapt those events to the shared secret, approved-spec, approval, and integrate checks. Review the exact plugin hook definitions in Codex with `/hooks` before relying on them. Codex skips non-managed plugin hooks until they are reviewed and trusted. Hook errors, disabled hooks, and certain specialized tool paths can let an action continue, so hooks are a local guardrail rather than an enforcement boundary.

The approve skill disables implicit invocation. Type `$approve <slug>` or `$approve <slug> --plan` yourself when ready; a Codex `UserPromptSubmit` hook records a one-use intent for five minutes, and the `PreToolUse` hook requires an exact spec/plan match before the shared approve guard records it. The worktree, session, Git user name, unique document path and content must still match. The next prompt clears a pending approval. Reread a changed document before issuing a fresh command. After an upgrade, review hook trust again. If your client does not pass the standalone prompt through, the reviewer can record approval directly from their own terminal. An approval recorded in a spec README is workflow state; it is not independent proof of the approver's identity. This repository's `main` branch requires one non-author GitHub review, approval after the latest push, and the `checks (python 3.9)`, `checks (python 3.12)`, and `lifecycle gate (aidlc ci)` status checks; stale approvals are dismissed and administrators are included. Configure those protections in any other repository that adopts the plugin.

The secret hook requires `gitleaks` on `PATH`. It fails closed when the scanner is missing or the scan fails. CI must run on the pull request head and its status checks must be required before merging. Keep `.aidlc.json`, lifecycle evidence, hook scripts, and workflow files under normal repository review and ownership controls.

## DeepSeek

After installing the bundle, follow [DeepSeek setup](DEEPSEEK.md) to select the provider for a CLI session and its read-only reviews. The launcher sets `AEGISOPS_HARNESS_PLUGIN_ROOT` automatically.

## Read-only reviewer

The plan and verify skills call `scripts/codex-review.py`. Each run starts an authenticated, ephemeral Codex process with `--sandbox read-only` and captures the final report outside the repository. The sandbox limits writes. It can still read files and credentials available to the local Codex installation.

| Mode | Review input | Report |
|---|---|---|
| `--mode readiness` | Spec, plan and tasks before implementation | [Readiness checklist](plugins/aegisops-harness/references/readiness-review.md), `READY` or `NOT_READY` |
| `--mode review` (default) | Spec and committed diff from `--base` | [Code checklist](plugins/aegisops-harness/agents/code-reviewer.md), `APPROVE` or `REQUEST_CHANGES` |
| `--mode fix --bug "summary"` | Unused slug, short non-sensitive bug description and committed diff from `--base` | Code checklist with acceptance based on the bug and its regression test |

Exit zero means the helper received a well-formed report. Read the verdict before proceeding. A failed process, missing evidence field, conflicting verdict or approval with an open blocker stops the helper. Cite a file and line (`src/api.py:12`) or a named test (`test_payment` or `TestPayment`) on each code check. Readiness accepts file and line, criterion IDs or task IDs. Each finding needs a location and a proposed fix. The caller must still check that the cited evidence supports the conclusions.

## Migration from Claude Code

Keep Claude's existing plugin marketplace and install commands. Install Codex separately from the same checkout, set `AEGISOPS_HARNESS_PLUGIN_ROOT`, review and trust its hooks, then run `aidlc rules init --runtime codex` in each repository. Do not replace the target's existing `AGENTS.md`; the initializer preserves its text and appends a marked rules section. Continue using the same `.aidlc.json`, specs, plans, tasks, evidence, and engine commands in both runtimes.

## Verification limits

The deterministic eval provisions throwaway repositories for both adapters and validates shared stage and approval behavior. Structural tests validate the plugin manifests, all 12 generated skills, Codex event translation, negative hook cases, one-use explicit approvals, and read-only reviewer invocation. They do not substitute for installing the plugin in the Codex desktop runtime and exercising real skill selection and hook execution. That end-to-end check remains required before declaring runtime parity.

Official references: [Codex plugin packaging](https://developers.openai.com/plugins/build/plugins), [Codex skills](https://developers.openai.com/codex/skills/), [Codex hooks](https://developers.openai.com/codex/hooks/), [Codex custom subagents](https://developers.openai.com/codex/multi-agent), [Codex CLI reference](https://developers.openai.com/codex/cli/reference).
