# DeepSeek with AegisOps

Choose **Claude Code** or **Codex CLI** as the host. DeepSeek processes prompts, source excerpts and tool results that the host sends to its model. Check your project's data policy and [DeepSeek pricing](https://api-docs.deepseek.com/quick_start/pricing/) before use. Use a trusted checkout and tools. Child processes may inherit credentials.

## Start a session

Use Python 3.9+ and a checkout of the plugin. The host and the [usual tools](README.md#requirements) must be on PATH. For Codex, [install the local bundle and review its hooks](CODEX.md#install-the-local-plugin) first. Use the same revision for the launcher and the bundle. For Claude Code, the launcher loads the checkout directly.

Set `DEEPSEEK_API_KEY` from a secret manager or enter a [DeepSeek Platform key](https://platform.deepseek.com/api_keys) at a hidden prompt. This Bash example keeps the variable local to a subshell. Run it from the **target repository** and adjust the launcher path.

```bash
(
  read -rs -p 'DeepSeek API key: ' DEEPSEEK_API_KEY
  printf '\n'
  export DEEPSEEK_API_KEY
  python3 /path/to/aegisops-harness/plugins/aegisops-harness/scripts/deepseek.py codex
)
```

Replace `codex` with `claude` for Claude Code. Both use `deepseek-flash` by default. Add `--model deepseek-v4-pro` for Pro. Review uses the writer's model unless you select another with `--review-model`. For example, with the key already exported, use Flash for implementation and Pro for review.

```sh
python3 /path/to/aegisops-harness/plugins/aegisops-harness/scripts/deepseek.py claude --review-model deepseek-v4-pro
```

Check the startup model, then try `/aegisops-harness:aidlc` in Claude Code or `$aidlc` in Codex with no arguments. It should list the project's specs. The existing commands, spec files, approvals and CI configuration carry over. Exit and start your usual CLI to switch back. The launcher writes no client settings. Normal host history and caches still apply.

## How routing works

- **Claude Code** uses DeepSeek's [Anthropic endpoint](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code/). The launcher clears inherited Anthropic API credentials and `ANTHROPIC_CUSTOM_HEADERS` for this process. The session maps the reviewer's Sonnet alias and the host's subagent model together. This also affects other Sonnet or inherited subagents. Haiku background work uses Flash.
- **Codex CLI** uses the [Responses endpoint](https://api-docs.deepseek.com/quick_start/agent_integrations/codex/) and a [bundled catalog](plugins/aegisops-harness/codex/deepseek-models.json) with coding instructions, shell and patch tools. The launcher uses `--no-daemon` to start a fresh session and disables web search for this profile. It requires a CLI with that flag and custom catalog support.
- **Codex review** starts a separate ephemeral, read-only CLI. The launcher sets `AEGISOPS_DEEPSEEK_REVIEW_MODEL` for this process. Exporting the API key alone leaves ordinary Codex reviews on the existing provider. To run just a DeepSeek review from a terminal with the key exported, use the following command in the target repository.

```sh
AEGISOPS_DEEPSEEK_REVIEW_MODEL=deepseek-v4-pro \
  python3 /path/to/aegisops-harness/plugins/aegisops-harness/scripts/codex-review.py my-feature --base origin/main
```

The launcher sets the non-secret selector in the Codex shell policy for this session. An invalid model or missing key stops DeepSeek review. If the shell filters the key or the sandbox blocks outbound requests, use the terminal command with the same spec and base. Never paste a key into chat, a command argument, a spec or a settings file.

## Verification scope

`python3 -m unittest discover -s tests -p test_deepseek.py` uses stand-in CLIs and synthetic credentials. It checks routing and failure handling offline. With both CLIs installed, run the [loopback smoke test](evals/README.md#optional-deepseek-cli-smoke-test) to check the committed plugin without a funded key.

A live check requires a permitted test project, a funded key and trusted hooks. Confirm the selected model, inspect the skill source, verify that an unapproved spec stays blocked and run a review on a test change. The launcher targets the CLIs. It does not configure desktop or IDE sessions.
