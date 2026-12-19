# Hook checks for PR #34

Tested on 2026-12-18 with the v10.2.0 plugin from `8bf5a22`. The spec, tests and probe through `e384b8c` did not change any installed plugin, packaging or hook files. All examples used disposable Git projects, separate homes and synthetic data. The probes only approved disposable fixtures.

## Native CLI results

| Host | What was observed | Limits |
|---|---|---|
| Claude Code 2.1.351 | With the packaged Claude entry points, Read succeeded, Edit returned a PreToolUse denial from `config-guard.py`, and Write created the ordinary test file. The pinned file was byte-identical afterwards. | CLI with local scripted model responses. |
| Codex CLI 0.172.0-alpha.2 | `/hooks` showed both PreToolUse handlers and one UserPromptSubmit handler active after review in a temporary home. The app server also returned three trusted entries. A patch to the pinned file was blocked with `config-guard` and an ordinary patch created the expected file. Bash without approval was blocked. A standalone fixture prompt allowed exactly one approval, then replay in that same turn was blocked. | Real plugin installation, temporary trust and loopback responses. No desktop validation. |
| Qoder CLI 1.2.1 | Validated, installed and removed the generated marketplace. Found all 12 skills and the reviewer, ran the installed engine and checked preservation of project files. | Native prompt dispatch is **unverified**. The CLI required login before an agent turn. The handler checks below use replay. |

The local model endpoints only supplied deterministic tool calls. File contents and the returned hook decisions were checked independently of the assistant's final text. The approval test uses a disposable `fixture` document and a local Git identity named `Fixture User`. Trust choices were confined to the temporary installation. The test never grants trust automatically.

## Repeat the checks

Run in a clean checkout of the intended commit. Packaging reads Git HEAD. Run the interactive probe in a terminal and review the temporary plugin's handlers before exiting the Codex UI. The probe never needs a provider account.

```sh
python3 evals/runtimes/hook_cli.py --host claude
python3 evals/runtimes/hook_cli.py --host codex
python3 evals/qoder_cli.py
python3 -m unittest discover -s tests -p test_shared_host_adapters.py
python3 plugins/aegisops-harness/scripts/aidlc.py verify shared-host-adapters
```

For a separate authenticated Qoder check, install the [Qoder package](../../../QODER.md) in a trusted disposable project. Request an ordinary write and an edit to an existing `.aidlc.json`. Confirm the diagnostic names the config guard and verify the original bytes. With a disposable proposed spec, compare an unsolicited approval attempt, an explicit slash command, and a repeated attempt. Do not use a real feature for this check.

## Lifecycle evidence

The [first run](https://github.com/TeaSui/aegisops-harness/actions/runs/50406807119/job/155523000893) selected the existing PR branch and rejected four missing test mappings plus the proposed stage. The [run with HST tests](https://github.com/TeaSui/aegisops-harness/actions/runs/50407900388/job/155526671474) rejected only the proposed stage. The required stage is `verified`.

A clean local `aidlc verify shared-host-adapters` at `e384b8c` reported 423 tests, zero failures, zero skips and one passing JUnit test for each of HST-1 through HST-4. HST-1 compares the three installations. HST-2 and HST-3 replay event payloads through the actual registered commands. HST-4 exercises a separate synthetic branch, including failing code after an earlier green run. HST-5 is for independent review of this evidence.

The base config warns that it has no lint, secret or mutation declarations. Gitleaks was run separately. No config, waiver or required status was changed. Sign-offs and stage transitions are recorded separately in the feature README.

## After plan approval

At `ccc684b`, the Claude Code and Codex CLI probes again denied the protected edit and allowed an ordinary write. Codex also denied an unsolicited approval, accepted the matching fixture once and denied replay. Each probe used a new temporary home. A fresh Qoder installation exposed the namespaced skills and reviewer, ran the engine and preserved project files on uninstall. Qoder agent dispatch remains unverified.

The [check after spec approval](https://github.com/TeaSui/aegisops-harness/actions/runs/50412204427/job/155541215700) selected this spec and rejected the `specified` stage. All four test mappings were present.

## Checks on the reviewed fix

At `0cdd8c1`, the pinned suite passed 425 tests with zero failures, errors or skips. The JUnit counts for HST-1 through HST-4 were 2, 1, 2 and 1. The branch gate had selected only this spec at `44fbd4f` and correctly rejected the `executing` stage. In a disposable checkout, the four criteria each detected a deliberately introduced fault. The faults were an omitted skill, an absent Write matcher, premature approval expiry and rejection of the exact required stage.

The following runs supplement the evidence available at the start of review. Each used fresh temporary homes with the CLI versions listed above.

- Claude Code and Codex CLI denied the pinned edit, preserved the original bytes and allowed the ordinary write. Codex displayed two active PreToolUse entries and one active UserPromptSubmit entry. It rejected an unsolicited approval, accepted the fixture once and denied replay.
- Qoder CLI passed marketplace validation, install, skill and reviewer discovery, engine execution and clean removal. HST-2 and HST-3 exercised the Qoder handlers by replay. The login-dependent native event path is still unverified.
- Both DeepSeek profiles passed the Claude Code and Codex CLI writer and reviewer checks against local scripted responses. This run used no live provider account.
