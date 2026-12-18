---
decision: GO
---
## Checks

- CI: green on [PR #41](https://github.com/TeaSui/aegisops-harness/pull/41) at 9e35de6. [GitHub Actions](https://github.com/TeaSui/aegisops-harness/actions/runs/50313994029) passed both Python jobs and the lifecycle gate against the Codex adapter branch.
- The [review](review.md) closed R1–R7. DSK-1 to DSK-4 matched 2, 2, 8 and 3 tests. Local loopback checks covered both hosts, both model IDs and a separate readiness review with a synthetic key. Live inference remains untested.
- No schema, data or settings migration. Install the matching Codex bundle before using its launcher. Claude Code loads the checkout directly. Select the provider only through the [documented launcher](../../../DEEPSEEK.md). A key alone leaves the usual review route unchanged.

## Rollback

Close the opt-in process and start the standard host. If the bundle was updated, restore the previous bundle and use the corresponding launcher. To undo the change on the base branch, revert the squash commit for #41 and rerun CI. No data rollback is needed.

## Post-release verification

Run `python3 evals/runtimes/deepseek_cli.py` with Claude Code and Codex CLI on PATH. Expect exit 0, all four host/model combinations and a successful readiness report. In a permitted test project with trusted hooks and a funded key, confirm the chosen writer and reviewer models, inspect a read-only review and verify that an unapproved workflow stays blocked. End the session and check ordinary provider routing.
