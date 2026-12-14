# AegisOps-Harness evals

Maintainer tooling, not loaded into agent sessions. The headless session suites were removed in 8.0.0 with the lifecycle features they measured; the deterministic description lint remains.

```bash
python3 evals/descriptions/run.py       # --top 15 shows the most similar pairs, collisions or not
python3 evals/runtimes/run.py           # Claude/Codex adapter contract against the shared lifecycle engine
```

The runtime contract eval provisions throwaway repositories for both adapters, confirms their rule installation paths,
and checks that the shared engine reports the same initial stage and blocks stage advancement without approval. This
does not claim model behavior, Codex desktop installation, or live hook execution; those require supported runtimes.

Checks for each `skills/*/SKILL.md`:

- The frontmatter is valid YAML (the same Ruby check as `tools/check-setup.py`; skipped with a warning when Ruby is missing).
- There is a `description`, and `name` equals the folder name.
- A skill is model-invocable (no `disable-model-invocation`) and its description is at most 34 words, since it sits in every session's context; the two docs commands keep `disable-model-invocation: true`.
- No two descriptions collide (TF-IDF cosine above the threshold) unless `descriptions/allowlist.json` names the pair and says what tells them apart; an entry whose pair no longer collides is reported stale.

A change to a skill description must keep this green. It costs nothing and runs in CI on every push.
