## T1: Guard every patch operation
Blocked by: none
Covers: CAI-1
- [x] test_cai_1_patch denies protected moves, mixed edits and ambiguous patches
- [x] test_cai_1_patch permits a pure spec checkbox toggle
Test: python3 -m unittest discover -s tests -p test_codex_adapter.py -k test_cai_1
Files: plugins/aegisops-harness/hooks/codex-pre-tool-use.py, tests/test_codex_adapter.py

## T2: Validate reviewer responses
Blocked by: none
Covers: CAI-2
- [x] test_cai_2_review rejects contradictory or incomplete reports without disclosing failure output
Test: python3 -m unittest discover -s tests -p test_codex_adapter.py -k test_cai_2
Files: plugins/aegisops-harness/scripts/codex-review.py, tests/test_codex_adapter.py

## T3: Require explicit fix review
Blocked by: T2
Covers: CAI-3
- [x] test_cai_3_fix confirms the bug prompt and rejects ordinary reviews missing a spec
Test: python3 -m unittest discover -s tests -p test_codex_adapter.py -k test_cai_3
Files: plugins/aegisops-harness/scripts/codex-review.py, tests/test_codex_adapter.py

## T4: Preserve repository instructions
Blocked by: none
Covers: CAI-4
- [x] test_cai_4_rules confirms byte preservation and graceful optional discovery
Test: python3 -m unittest discover -s tests -p test_codex_adapter.py -k test_cai_4
Files: plugins/aegisops-harness/scripts/aidlc_lib/commands.py, tests/test_codex_adapter.py

## T5: Generate correct Codex paths
Blocked by: T3
Covers: CAI-5
- [x] test_cai_5_generation checks paths, self-import avoidance and fix review usage
Test: python3 -m unittest discover -s tests -p test_codex_adapter.py -k test_cai_5
Files: plugins/aegisops-harness/scripts/build_codex_skills.py, plugins/aegisops-harness/codex/skills/**, tests/test_codex_adapter.py
