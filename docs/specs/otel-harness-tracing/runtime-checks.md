# Runtime checks on 2026-12-15

## Collector

At `013d0283e54c2f87539bac85c16d4eb29d16c149`, Collector Contrib 0.167.0 passed the [synthetic E2E](https://github.com/TeaSui/aegisops-harness/actions/runs/49463656045) and the same exercise on macOS arm64. Downloaded artifact 16844375425 matched SHA-256 `633e15bc1527a428bd4451434966f20672c19b3e778bcaa3a22be65601a6f70c`. Revalidating its decoded file against the three trace IDs returned six spans. Its native_runtime_verified field is false. The local Darwin arm64 release archive matched SHA-256 `0b4da1f3a069c99d4c065ddead9247c8a10a85c10879b439231ff4057db1b798`.

## Native checks still open

- Claude Code 2.1.332 loaded the checkout at `8f0440ea` with the AIDLC skill visible in the init event. A fresh empty repository and loopback Collector produced zero matching status spans. The initial run timed out at 100 seconds. A second run recorded nine API retries with authentication_failed and timed out at 135 seconds.
- Codex 0.177.1 installed the local marketplace alongside the earlier plugin. App-server discovery on the package at `060662a` returned the portable AIDLC skill path and no adapter hooks. A clean installation from a temporary compatibility package without the portable manifest resolved the generated skill and three **untrusted** hooks. Discovery alone does not verify execution.
- The installed compatibility bundle from `4009234` resolves the enabled `codex/skills/aidlc/SKILL.md` under the separate local marketplace. App-server discovery reported untrusted for UserPromptSubmit and both PreToolUse entries (Bash and apply_patch). Trust was left to the operator. A matching native run is still required for each runtime.
