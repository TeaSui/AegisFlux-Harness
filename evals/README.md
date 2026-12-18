# AegisOps-Harness evals

Maintainer tooling, not loaded into agent sessions. The headless session suites were removed in 8.0.0 with the lifecycle features they measured; the deterministic description lint remains.

```bash
python3 evals/descriptions/run.py       # --top 15 shows the most similar pairs, collisions or not
python3 evals/runtimes/run.py           # Claude/Codex adapter contract against the shared lifecycle engine
```

The runtime contract eval provisions throwaway repositories for both adapters, confirms their rule installation paths,
and checks that the shared engine reports the same initial stage and blocks stage advancement without approval. This
does not claim model behavior, Codex desktop installation, or live hook execution; those require supported runtimes.

## Optional DeepSeek CLI smoke test

With Git, Python 3.9+, Claude Code and Codex CLI on `PATH`, run the following from a trusted checkout.

```sh
python3 evals/runtimes/deepseek_cli.py
```

This packages **committed HEAD** into a temporary directory, installs the local Codex bundle in a fresh `CODEX_HOME` and runs both CLIs in an empty test repository. It supplies a synthetic key and redirects the launcher's model requests to a streaming server on `127.0.0.1`. The server returns fixed text and never requests tool execution. The fixture uses a temporary home and leaves the user's hook trust unchanged.

Check the four host/model results for the expected route, bearer authentication, model ID, skill name and tools. A fifth request exercises the read-only Codex readiness process and its final report. This check needs loopback sockets and compatible CLI versions. It is separate from CI and does not measure live model quality or hook execution.

## Description lint

Checks for each `skills/*/SKILL.md`:

- The frontmatter is valid YAML (the same Ruby check as `tools/check-setup.py`; skipped with a warning when Ruby is missing).
- There is a `description`, and `name` equals the folder name.
- A skill is model-invocable (no `disable-model-invocation`) and its description is at most 34 words, since it sits in every session's context; the two docs commands keep `disable-model-invocation: true`.
- No two descriptions collide (TF-IDF cosine above the threshold) unless `descriptions/allowlist.json` names the pair and says what tells them apart; an entry whose pair no longer collides is reported stale.

A change to a skill description must keep this green. It costs nothing and runs in CI on every push.
