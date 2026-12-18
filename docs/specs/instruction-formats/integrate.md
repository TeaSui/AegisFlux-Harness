---
decision: GO
---
## Checks

- CI: green on [PR #41](https://github.com/TeaSui/aegisops-harness/pull/41) at 9e35de6. [GitHub Actions](https://github.com/TeaSui/aegisops-harness/actions/runs/50313994029) passed Python 3.9, Python 3.12 and the lifecycle gate against the Codex adapter branch.
- The [review](review.md) closed R1–R7. FMT-1 through FMT-5 matched 2, 2, 3, 3 and 2 passing tests. Static checks covered 12 generated skills and 44 references. Targeted mutations and gitleaks ran separately because the base configuration does not declare these guardrails.
- No flag or schema migration. Update canonical instructions before regenerating Codex skills and the command map. Back up project notes before refreshing managed copies. Resolve ambiguous delimiters before running sync.

## Rollback

Revert the squash commit for #41 on its target branch, reinstall the previous plugin bundle and restore any refreshed managed files from the project backup. Preserve later team edits outside the managed section. No database changes are involved.

## Post-release verification

Run `python3 tools/check-setup.py`, `python3 plugins/aegisops-harness/scripts/build_codex_skills.py --check`, `python3 tools/map.py --check` and `python3 evals/runtimes/run.py`. Expect exit 0, matching skills and both hosts refusing approval without user intent. In a disposable project confirm that syncing an example containing literal managed markers exits 2 and leaves the original file unchanged.
