# Runtime checks on 2026-12-15

## Collector

At `013d0283e54c2f87539bac85c16d4eb29d16c149`, Collector Contrib 0.167.0 passed the [synthetic E2E](https://github.com/TeaSui/aegisops-harness/actions/runs/49463656045) and the same exercise on macOS arm64. Downloaded artifact 16844375425 matched SHA-256 `633e15bc1527a428bd4451434966f20672c19b3e778bcaa3a22be65601a6f70c`. Revalidating its decoded file against the three trace IDs returned six spans. Its native_runtime_verified field is false. The local Darwin arm64 release archive matched SHA-256 `0b4da1f3a069c99d4c065ddead9247c8a10a85c10879b439231ff4057db1b798`.

## Native checks still open

- Claude Code 2.1.332 loaded the checkout at `8f0440ea` with the AIDLC skill visible in the init event. A fresh empty repository and loopback Collector produced zero matching status spans. The initial run timed out at 100 seconds. A second run recorded nine API retries with authentication_failed and timed out at 135 seconds.
- Codex 0.177.1 installed the local marketplace alongside the earlier plugin. App-server discovery on the package at `060662a` returned the portable AIDLC skill path and no adapter hooks. A clean installation from a temporary compatibility package without the portable manifest resolved the generated skill and three **untrusted** hooks. Discovery alone does not verify execution.
- The installed compatibility bundle from `4009234` resolves the enabled `codex/skills/aidlc/SKILL.md` under the separate local marketplace. App-server discovery reported untrusted for UserPromptSubmit and both PreToolUse entries (Bash and apply_patch). Trust was left to the operator. A matching native run is still required for each runtime.

## Standalone observer and branch CI

At `d926d26`, an ephemeral read-only Codex CLI 0.177.1 turn executed `git status --short` in an empty temporary repository. A copy of the fresh JSONL stream went directly to `tools/otel-native.py codex`. Both processes exited 0. The loopback Collector decoded one agent and one shell child with a matching parent and trace `dc2334d66051adfd7ccbadc57477e6e2`. The terminal usage event and span agreed on 35,275 input tokens including 28,593 cached, 53 output and 0 reasoning. No operator rate card was set and cost was absent. The observer measured 5,441,413,292 ns for the agent and 19,250 ns between the shell events. Buffered events can arrive together, so these intervals cannot establish actual shell or inference time. This exercise did not invoke the AIDLC skill or prove hook execution.

The [Collector E2E for this revision](https://github.com/TeaSui/aegisops-harness/actions/runs/49466928157) produced artifact 16843844404. Its downloaded SHA-256 matched `757ab816389f7e3648a809903c5a43fd484a7fed9807d54a87f105b3c5fee2e8`. Local validation of the three synthetic trace IDs and decoded file returned six spans. The workflow reports native_runtime_verified=false.
