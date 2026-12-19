# Qoder CLI adapter

Use the same project specs and AIDLC engine in Qoder CLI. The generated package contains one native marketplace entry, 12 skills, an inherited-model reviewer, project rules and hooks. Choose the model in Qoder. The [DeepSeek launcher](DEEPSEEK.md) supports Claude Code and Codex CLI.

## Install

Use [Qoder CLI](https://docs.qoder.com/cli/installation) with plugin support, Python 3.9+, Git and gitleaks. The commands below use `qodercli` 1.2.1. From the AegisOps repository, build the current **committed** revision into a new directory. Inspect [the registered hooks](adapters/qoder/hooks/hooks.json) before installing.

```sh
catalog="$HOME/.local/share/aegisops-harness/qoder/$(git rev-parse HEAD)"
python3 tools/package-qoder.py "$catalog"
qodercli plugins validate "$catalog/plugins/aegisops-harness"
qodercli plugins marketplace add "$catalog"
qodercli plugins install aegisops-harness@aegisops-harness
qodercli plugins list --json
qodercli skills list
qodercli agents list
```

Use the enabled plugin's `installPath` from the JSON output. Confirm that `aegisops-harness:aidlc` and `aegisops-harness:code-reviewer` appear. Restart Qoder or run `/plugins reload`. To try a build in one session, use `qodercli --plugin-dir "$catalog/plugins/aegisops-harness"` without installing another copy.

## Set up each project

Run these commands at the root of the repository you want to work on. Replace the example path with `installPath` or the absolute plugin directory for a development session.

```sh
export QODER_PLUGIN_ROOT="/absolute/path/to/plugins/aegisops-harness"
python3 "$QODER_PLUGIN_ROOT/scripts/aidlc.py" rules init
python3 "$QODER_PLUGIN_ROOT/scripts/aidlc.py" status
qodercli
```

In Qoder, run `/aegisops-harness:aidlc` with no argument. An empty project has no specs yet. To begin a feature, enter `/aegisops-harness:aidlc Add CSV export for completed orders`. The [SessionStart hook](adapters/qoder/hooks/session-start.py) supplies absolute paths to the model. Qoder sets `QODER_PLUGIN_ROOT` and `QODER_PLUGIN_DATA` for plugin hooks. If that context is unavailable, verify the installed path before invoking any bundled script.

Qoder reads [project memory](https://docs.qoder.com/cli/memory) from `AGENTS.md` and `.qoder/rules/`. Commit the project rules. Initializing rules preserves existing files and leaves `AGENTS.md` alone. After an update, `rules sync` refreshes only plugin-owned `aegisops-*.md` copies. Keep team conventions and incidents in their own files.

## Approve one document at a time

Submit a standalone command after reading the document. For example, to approve the spec and later its plan, send the following commands **in separate turns**, each at its own stop.

```text
/aegisops-harness:approve csv-export
/aegisops-harness:approve csv-export --plan
```

The [prompt hook](plugins/aegisops-harness/hooks/approval.py) records one attempt for five minutes, scoped to the session, Git worktree, `git config user.name`, slug, document path and content digest. The document must exist and its slug must resolve uniquely. If it changes before the tool call, reread it and approve again. The check covers the moment of tool invocation. Another prompt in that session clears the intent. The [tool hook](plugins/aegisops-harness/hooks/integrate-gate.py) consumes it before checking the exact command. A conversational answer or delegated request cannot grant approval in Qoder.

If your client does not deliver the literal slash command to `UserPromptSubmit`, the agent must stop. The person who reviewed the document can use their own terminal to run `python3 "$QODER_PLUGIN_ROOT/scripts/aidlc.py" approve csv-export` (add `--plan` only for a plan), then resume with `/aegisops-harness:aidlc csv-export`. Check hook trust and status in Qoder. Local hooks cover matching events only. Keep CI and independent human review required on protected branches.

Rule installation and sync refuse symlinked directories, linked rule destinations and files with multiple hard links. Review the links before replacing them with regular project files.

## Update or remove

Run `qodercli plugins uninstall aegisops-harness@aegisops-harness` and `qodercli plugins marketplace remove aegisops-harness`. The project's specs, instructions and rule copies remain. To upgrade, build a fresh directory at the new revision, repeat the installation and run `rules sync` with the new engine. Check the installed path and hook trust again.

## Verification

Run `python3 evals/qoder_cli.py` for installation, discovery, project memory and uninstall checks in a temporary home. Run `python3 -m unittest discover -s tests -p test_qoder.py` to replay synthetic hook events. Neither test requires a model key. Confirm actual prompt delivery and permissions in your trusted Qoder session before relying on them.

Official references include [plugins](https://docs.qoder.com/cli/plugins), [the manifest](https://docs.qoder.com/cli/plugins-reference), [skills](https://docs.qoder.com/cli/Skills), [subagents](https://docs.qoder.com/cli/subagent) and [hook events](https://docs.qoder.com/cli/hooks-reference).
