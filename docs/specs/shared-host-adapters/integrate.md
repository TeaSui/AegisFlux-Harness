---
decision: GO
---
## Checks

- CI: green on [PR #34](https://github.com/TeaSui/aegisops-harness/pull/34) at [2fc0ed8](https://github.com/TeaSui/aegisops-harness/commit/2fc0ed8ff2cb5e665dd01caa0089a508093acd2a). [GitHub Actions](https://github.com/TeaSui/aegisops-harness/actions/runs/50414305342) passed Python 3.9, Python 3.12 and the lifecycle gate against main.
- The [review](review.md) closed R1–R5. The pinned suite ran 425 tests with no failures, errors or skips. Six passing tests cover HST-1 through HST-4. The reviewer confirmed the [host evidence](runtime-checks.md) for HST-5. Authenticated Qoder agent events still need a separate check.
- No migration or flag change. Package the selected host from the reviewed revision, inspect its hook changes and back up team files before refreshing managed rules. DeepSeek remains optional for Claude Code and Codex CLI.
- GO covers handoff for independent human review of the latest push. Keep the PR in draft pending that review. No merge, release or change to branch protection is included.

## Rollback

Before merge, keep the current installation. If a release needs to be withdrawn, revert the PR merge on a reviewed branch and reinstall the last trusted plugin package. Remove newly added host registrations, review hook trust and restore only changed managed rules from backup. Keep team edits, specs and approvals. No database rollback is needed.

## Post-release verification

Run `python3 tools/check-setup.py` and `python3 evals/runtimes/run.py` from the released checkout. Expect twelve skills, zero structure errors and all three hosts blocked before approval. Run `python3 evals/runtimes/hook_cli.py` in a terminal and `python3 evals/qoder_cli.py` with fresh homes. Expect a denied pinned edit, an allowed ordinary write and single-use Codex approval, plus successful Qoder installation, discovery and removal. Follow the [authenticated Qoder procedure](runtime-checks.md#repeat-the-checks) before claiming native Qoder dispatch.
