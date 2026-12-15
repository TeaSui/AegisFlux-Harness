# Runtime checks on 2026-12-15

## Collector

At `013d0283e54c2f87539bac85c16d4eb29d16c149`, Collector Contrib 0.167.0 passed the [synthetic E2E](https://github.com/TeaSui/aegisops-harness/actions/runs/49463656045) and the same exercise on macOS arm64. Downloaded artifact 16844375425 matched SHA-256 `633e15bc1527a428bd4451434966f20672c19b3e778bcaa3a22be65601a6f70c`. Revalidating its decoded file against the three trace IDs returned six spans. Its native_runtime_verified field is false. The local Darwin arm64 release archive matched SHA-256 `0b4da1f3a069c99d4c065ddead9247c8a10a85c10879b439231ff4057db1b798`.

## Native runtime checks

- Claude Code 2.1.332 loaded the checkout at `8f0440ea` with the AIDLC skill visible in the init event. A fresh empty repository and loopback Collector produced zero matching status spans. The initial run timed out at 100 seconds. A second run recorded nine API retries with authentication_failed and timed out at 135 seconds.
- Codex 0.177.1 installed the local marketplace alongside the earlier plugin. App-server discovery on the package at `060662a` returned the portable AIDLC skill path and no adapter hooks. A clean installation from a temporary compatibility package without the portable manifest resolved the generated skill and three **untrusted** hooks. Discovery alone does not verify execution.
- The installed compatibility bundle from `4009234` resolves the enabled `codex/skills/aidlc/SKILL.md` under the separate local marketplace. App-server discovery reported untrusted for UserPromptSubmit and both PreToolUse entries (Bash and apply_patch). Trust was left to the operator. The subsequent trusted check is recorded below.

## Standalone observer and branch CI

At `d926d26`, an ephemeral read-only Codex CLI 0.177.1 turn executed `git status --short` in an empty temporary repository. A copy of the fresh JSONL stream went directly to `tools/otel-native.py codex`. Both processes exited 0. The loopback Collector decoded one agent and one shell child with a matching parent and trace `dc2334d66051adfd7ccbadc57477e6e2`. The terminal usage event and span agreed on 35,275 input tokens including 28,593 cached, 53 output and 0 reasoning. No operator rate card was set and cost was absent. The observer measured 5,441,413,292 ns for the agent and 19,250 ns between the shell events. Buffered events can arrive together, so these intervals cannot establish actual shell or inference time. This exercise did not invoke the AIDLC skill or prove hook execution.

The [Collector E2E for this revision](https://github.com/TeaSui/aegisops-harness/actions/runs/49466928157) produced artifact 16843844404. Its downloaded SHA-256 matched `757ab816389f7e3648a809903c5a43fd484a7fed9807d54a87f105b3c5fee2e8`. Local validation of the three synthetic trace IDs and decoded file returned six spans. The workflow reports native_runtime_verified=false.

## Claude Code with the local plugin at `130ad01`

Claude Code 2.1.332 used its existing first-party session in an empty temporary Git repository. The test process excluded provider overrides inherited from the shell. The installed account settings were unchanged. Invoking `/aegisops-harness:aidlc` with the checkout as `--plugin-dir`, `--include-hook-events` and `--output-format stream-json` produced one status call to this checkout. A copy of the fresh event stream went to `tools/otel-native.py claude`. Neither process persisted the raw stream.

With the settings only on the outer process, the agent and tool arrived but the status span was absent. A separate control invoked the CLI successfully on a different trace. In the successful native run the skill received explicit loopback settings for its status command as described in [the guide](../../telemetry.md#observe-one-native-turn). Initialization identified the local plugin and skill. All three PreToolUse responses succeeded, with no permission denials. Claude and the observer exited 0.

Collector Contrib 0.167.0 decoded three successful spans on trace `95860b732d1fc897e3a92e94b1ec4060`. The status and agent spans shared the supplied parent. The shell was a child of the agent.

| Operation | Observed duration in ns | Checked data |
| --- | ---: | --- |
| `aegisops.aidlc.status` | 30,169,666 | runtime claude, command status, exit 0 |
| `aegisops.agent` | 4,083,548,916 | 37,690 input, 379 output, runtime USD estimate 0.0816783 |
| `aegisops.tool` | 325,329,792 | category shell, success |

The terminal usage event reported 4 uncached input, 18,683 cache read and 19,003 cache creation tokens. The sum, output and cost matched the observer. These are observed timings and a runtime estimate.

## Session correlation at `130ad01`

Four tests passed with `python3 -m unittest discover -s tests -p 'test*telemetry*.py' -k session`. The real Collector exercise and [local Langfuse readback](../telemetry-providers/runtime-checks.md) confirmed both synthetic traces under one session. The real Claude test above did not export a session identifier.

## Trusted Codex checks on 2026-12-15

Tested Codex CLI 0.177.4 on macOS arm64 in a new temporary Git repository. App-server discovery showed all three handlers from `aegisops-harness@aegisops-harness-local` enabled and trusted. The installed compatibility bundle was built at `4009234`. The installed hooks and generated skill matched the checkout. As specified in the generated skill, `AEGISOPS_HARNESS_PLUGIN_ROOT` pointed to the plugin checkout, so the status call used the updated engine at `57afe4c`. No trust records were edited.

### Installed skill and command trace

The app server selected the enabled local `codex/skills/aidlc/SKILL.md` by its discovered path in an ephemeral read-only thread. The turn supplied the same loopback command settings as the Claude test, with runtime codex and a fresh parent. It allowed network access for the Collector. Both local `hook/completed` notifications identified the adapter's `codex-hooks.json` source. UserPromptSubmit completed in 48 ms and PreToolUse for Bash in 159 ms. The third handler matches apply_patch and did not apply to this read-only operation. A separate SessionStart handler outside this adapter failed. The turn completed, with one status command and exit 0.

Collector Contrib 0.167.0 decoded trace `cd375b3c69b87aa9277c30e3d73f1bea` with the supplied parent. Its one successful `aegisops.aidlc.status` span lasted 25,567,958 ns. The exact attributes were command status, runtime codex and exit code 0. The trace differs from the Claude trace. A separate synthetic smoke probe was accepted and the Collector decoded one probe span.

### Native event observer

A separate fresh `codex exec --ephemeral --json --sandbox read-only` turn requested the same local skill for an empty-repository status call. The stdout event stream was copied in memory to `tools/otel-native.py codex`. Codex and the observer both exited 0. The stream included three error items, one mentioning a hook. The status command completed successfully. No error content or raw native stream was retained.

Collector trace `74134267d555114be315e774149aad2b` contained a successful agent and one successful shell child. The terminal usage and agent attributes agreed on 37,391 input tokens including 29,623 cached, 125 output tokens and 0 reasoning tokens. No price was supplied and cost was absent. The observed agent span was 9,190,330,417 ns against a separately timed 9,190,352,458 ns between turn events. The 19,083 ns shell interval measures buffered event arrival. The CLI stream alone cannot establish hook execution. The app-server run above provides that evidence independently.

An earlier read-only turn on trace `aa6ace744b54a6704a76e3382120d00a` produced two shell observations, first an error without a successful command exit and then a successful status call. The observer preserved both outcomes. Neither observer run supplied the separate app-server status span.

### Independent Claude timing check at `e2170b2`

The earlier run at `130ad01` retained only a span duration. A fresh first-party Claude Code 2.1.332 run used the same status-only setup after the observer changes at `599a3f1`. A separate monotonic clock sampled each event immediately before forwarding it to the observer. Init to result took 4,134,983,541 ns. The decoded agent span took 4,134,853,959 ns, a difference of 129,582 ns. This measures event arrival, including scheduling jitter.

Collector Contrib 0.167.0 received trace `b464f8e01b943b8dd21d61c09c8e8275`. Status (30,837,500 ns) and agent shared a parent. The shell (342,721,917 ns) was the agent's child. All three spans succeeded. The CLI selected the local plugin and skill, ran the requested status command once, reported three successful PreToolUse responses and zero permission denials. The CLI and observer exited 0. The CLI-only E2E attribute reader rejected the cost double. Reading the same decoded file with native numeric types confirmed 37,785 input tokens (4 uncached, 22,216 read, 15,565 written), 360 output and a runtime estimate of USD 0.0680896, matching the terminal event.
