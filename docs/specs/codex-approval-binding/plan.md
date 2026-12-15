# PLAN: Bind Codex approvals to one repository and approver

## Approach
The prompt hook stages only an exact plain-text approval. Bind a short-lived private file to the session, canonical Git worktree, Git user.name, slug and spec or plan. Store digests for the session and local identity. A newer prompt replaces or revokes it. The Bash adapter routes to the shared integration gate, which invokes the Codex verifier directly for approval calls. The verifier atomically claims the record before inspecting it. It requires the matching event, a single simple approval invocation and a matching current binding. Any ambiguity, missing data or failure blocks the automated approval. The Claude transcript guard remains separate. Remove the inherited verification flag entirely.

## Trade-offs
- Git and the plugin data directory are local trust anchors. Git names are editable labels. Remote identity attestation would require an additional service.
- A mismatched attempt consumes the intent. Retrying requires a new prompt, which prevents reuse after a failed check.
- A conservative command grammar rejects wrappers and custom arguments. Humans retain direct Terminal access. A new hook build needs operator review.

## Files Affected
- plugins/aegisops-harness/hooks/{codex-approval,codex-pre-tool-use,integrate-gate}.py
- tests/test_codex_adapter.py, CODEX.md
- plugins/aegisops-harness/scripts/build_codex_skills.py and generated Codex skills

## Sequencing
Connect the verifier to the shared gate (T1), enforce binding (T2), test atomic consumption (T3), then align generated instructions (T4) and document recovery (T5). Run the pinned suite before independent review.
