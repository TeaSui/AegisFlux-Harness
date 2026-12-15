# PLAN: Preserve Codex adapter policy and reviewer integrity

## Approach
Translate Codex patch operations into shared guard calls for every affected source and destination. Only actual update pairs with precisely delimited checkbox changes qualify for the existing spec exception. Reject ambiguous inputs. Keep the reviewer sandbox read-only. Validate complete checklist evidence, findings and one final verdict for the selected mode. Use a fixed diagnostic on failure. Require an explicit fix selection plus a bug description in a spec-free run. Read managed files without newline conversion and keep optional rule discovery independent of initialization. Test the meaning of generated Codex paths.

## Trade-offs
- Conservative patch parsing can deny ambiguous edits. It avoids granting the checkbox exception when there is other text.
- Strict report validation may require a corrected response. A truncated report cannot substantiate approval.
- Explicit fix selection requires extra arguments and keeps missing specs fatal in ordinary review.
- Keeping the existing generator preserves one source for both runtimes. Semantic assertions supplement its byte comparison.

## Files Affected
- plugins/aegisops-harness/hooks/codex-pre-tool-use.py
- plugins/aegisops-harness/scripts/{codex-review,build_codex_skills,aidlc_lib/commands}.py
- plugins/aegisops-harness/codex/skills/** and tests/test_codex_adapter.py

## Sequencing
Patch guard (T1), report contract (T2), spec-free fix mode (T3), managed rules (T4), generated references (T5). Confirm the real reviewer invocation still satisfies the contract during pinned verification.
