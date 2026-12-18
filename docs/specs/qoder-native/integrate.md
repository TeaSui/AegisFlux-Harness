---
decision: GO
---
## Checks

- CI: green at 6d4a6c6 on [PR #42](https://github.com/TeaSui/aegisops-harness/pull/42). [GitHub Actions](https://github.com/TeaSui/aegisops-harness/actions/runs/50397247409) passed Python 3.9, Python 3.12 and the lifecycle gate on this branch against main.
- The [review](review.md) closed R1–R4. The pinned verification ran 380 tests without failures or skips. QDR-1 through QDR-4 matched 1, 2, 3 and 3 passing tests. The separate QDR-5 check installed and removed the plugin with Qoder CLI 1.2.1 in an isolated home.
- This decision covers the standalone Qoder conversion. Merging it as written would replace the Claude setup. Keep it separate from the Codex adapter until the maintainer chooses the packaging strategy. No schema migration, release or provider changes.
- The base config warns about undeclared guardrails. Setup checks, description lint, command map checks, gitleaks and eleven targeted mutation checks ran separately. No waiver was added.

## Rollback

Close sessions using the local plugin directory. For a persistent installation, use the [uninstall steps](../../../README.md#update-or-remove), then reinstall the prior plugin for the intended host. Removing the plugin preserves project rules, specs and team memory. Restore any intentionally refreshed managed copies from version control after reviewing local edits. If the conversion is merged and needs to be undone, revert the merge on the target branch and rerun its checks. No data rollback is required.

## Post-release verification

Run `qodercli plugins validate ./plugins/aegisops-harness` and expect 12 skills, one reviewer and eight hook declarations. Run `python3 evals/qoder_cli.py` and expect exit 0 with successful installation, discovery, engine and uninstall checks. In a trusted test project, confirm that Qoder passes through the literal approval prompt and rejects a second attempt. Authenticated model sessions and the IDE remain untested.
