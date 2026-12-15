# Codex adapter

Codex packages 12 runtime-adapted skill entry points and Codex hook wiring. Skill logic is generated from the existing Claude skill sources by `plugins/aegisops-harness/scripts/build_codex_skills.py`; `plugins/aegisops-harness/scripts/aidlc.py` remains the one shared lifecycle and verification engine. Claude's manifest, skills, hooks, and install path remain available.

## Install the local plugin

Build the Codex marketplace from a committed revision into a new directory. Use the native bundle even if the portable marketplace is already installed. Codex 0.177.1 resolves the portable manifest's default skill directory before the compatibility adapter. The bundle keeps the adapter manifest, generated skills, hooks and shared engine together. The source checkout and Claude package remain unchanged.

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

This writes rule copies to `.codex/rules/` and appends the full managed AegisOps rule section to `AGENTS.md`. Existing `AGENTS.md` content is preserved; `rules sync --runtime codex` refreshes only the marked AegisOps section. Codex reads `AGENTS.md` automatically. It does not process Claude's `@AGENTS.md` import syntax.

## Security and approvals

Codex's bundled hooks use `UserPromptSubmit`, `Bash`, and `apply_patch` events and adapt those events to the shared secret, approved-spec, approval, and integrate checks. Review the exact plugin hook definitions in Codex with `/hooks` before relying on them. Codex skips non-managed plugin hooks until they are reviewed and trusted. Hook errors, disabled hooks, and certain specialized tool paths can let an action continue, so hooks are a local guardrail rather than an enforcement boundary.

Type `$approve <slug>` or `$approve <slug> --plan` yourself as a standalone plain-text message. The prompt hook records a single use for five minutes. The command must run in the same Git worktree and Codex session with the same `git config user.name`, slug and approval type. A later prompt supersedes the intent. A failed match consumes it. Send a fresh prompt to retry. Keep plugin storage private and review any updated hook definitions in `/hooks` after reinstalling.

If hooks are unavailable, a human may run `python3 "$AEGISOPS_HARNESS_PLUGIN_ROOT/scripts/aidlc.py" approve <slug>` directly in their own terminal from the target worktree. Add `--plan` for a plan. The automated path rejects wrappers, compound commands, delegation and overrides such as `--by` and `--repo`. A local Git name is only a workflow label.

This repository's `main` branch requires one non-author GitHub review, approval after the latest push, and the `checks (python 3.9)`, `checks (python 3.12)`, and `lifecycle gate (aidlc ci)` status checks; stale approvals are dismissed and administrators are included. Configure those protections in any other repository that adopts the plugin.

The secret hook requires `gitleaks` on `PATH`. It fails closed when the scanner is missing or the scan fails. CI must run on the pull request head and its status checks must be required before merging. Keep `.aidlc.json`, lifecycle evidence, hook scripts, and workflow files under normal repository review and ownership controls.

## Read-only reviewer

The verify and readiness skills call `scripts/codex-review.py`. It starts a fresh ephemeral Codex process with `--sandbox read-only`, captures the final report outside the repository, and fails if Codex is missing, exits unsuccessfully, times out, or omits the required verdict. The Codex CLI must be installed and authenticated. The review process is separate from the writer; its read-only sandbox limits writes but does not hide files or credentials the local Codex installation can otherwise read.

## Migration from Claude Code

Keep Claude's existing plugin marketplace and install commands. Install Codex separately from the same checkout, set `AEGISOPS_HARNESS_PLUGIN_ROOT`, review and trust its hooks, then run `aidlc rules init --runtime codex` in each repository. Do not replace the target's existing `AGENTS.md`; the initializer preserves its text and appends a marked rules section. Continue using the same `.aidlc.json`, specs, plans, tasks, evidence, and engine commands in both runtimes.

## Verification limits

The deterministic eval provisions throwaway repositories for both adapters and validates shared stage and approval behavior. Structural tests validate the plugin manifests, all 12 generated skills, Codex event translation, negative hook cases, one-use explicit approvals, and read-only reviewer invocation. They do not substitute for installing the plugin in the Codex desktop runtime and exercising real skill selection and hook execution. That end-to-end check remains required before declaring runtime parity.

Official references: [Codex plugin packaging](https://developers.openai.com/plugins/build/plugins), [Codex skills](https://developers.openai.com/codex/skills/), [Codex hooks](https://developers.openai.com/codex/hooks/), [Codex custom subagents](https://developers.openai.com/codex/multi-agent), [Codex CLI reference](https://developers.openai.com/codex/cli/reference).
