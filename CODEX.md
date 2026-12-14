# Codex adapter (experimental)

The portable manifest is an initial packaging scaffold, not a production-ready adapter. Existing Claude skills still contain Claude-specific tool calls. Do not rely on this package for local enforcement in Codex. Hooks are intentionally disabled until event mapping and negative tests are complete.

## Shared engine

From a target Git repository, use the absolute path to the cloned harness:

```sh
python3 /path/to/aegisops-harness/plugins/aegisops-harness/scripts/aidlc.py status
python3 /path/to/aegisops-harness/plugins/aegisops-harness/scripts/aidlc.py verify FEATURE
python3 /path/to/aegisops-harness/plugins/aegisops-harness/scripts/aidlc.py ci
```

Keep the existing pinned CI gate and protected branch. Never record human approval on behalf of a user or merge without explicit authorization.

## Release blockers

- Translate all twelve skills and validate invocation and resume.
- Map project rules to AGENTS.md without overwriting user instructions.
- Map hook events and payloads; test denial of secret commits, approved-spec edits, premature merges and forged approvals.
- Run reviewer in an independent read-only context; fail closed if unavailable.
- Run existing regression suite and paired Claude/Codex end-to-end scenarios.
- Validate marketplace installation and hook trust on real Codex desktop.
- Do not advertise parity until all blockers pass.

Reference: https://developers.openai.com/plugins/build/plugins
