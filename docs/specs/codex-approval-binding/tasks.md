## T1: Require positive intent in the Codex gate
Blocked by: none
Covers: CAB-1
- [x] Only valid events with a consumed intent pass the approval guard
- [x] Inherited environment flags grant no approval
Test: python3 -m unittest discover -s tests -p test_codex_adapter.py -k test_cab_1
Files: plugins/aegisops-harness/hooks/{codex-pre-tool-use,integrate-gate}.py, tests/test_codex_adapter.py

## T2: Bind the intent to a local Git identity and worktree
Blocked by: T1
Covers: CAB-2
- [x] Mismatched targets, identities or commands are denied by test_cab_2_binding
Test: python3 -m unittest discover -s tests -p test_codex_adapter.py -k test_cab_2
Files: plugins/aegisops-harness/hooks/codex-approval.py, tests/test_codex_adapter.py

## T3: Consume a private record atomically
Blocked by: T2
Covers: CAB-3
- [ ] A concurrent race produces only one success
- [ ] Stale, invalid or superseded intents are refused without disclosing input
Test: python3 -m unittest discover -s tests -p test_codex_adapter.py -k test_cab_3
Files: plugins/aegisops-harness/hooks/codex-approval.py, tests/test_codex_adapter.py

## T4: Document supported approval paths
Blocked by: T3
Covers: CAB-4
- [ ] test_cab_4_compatibility confirms non-approval behavior and generated instructions
Test: python3 -m unittest discover -s tests -p test_codex_adapter.py
Files: plugins/aegisops-harness/scripts/build_codex_skills.py, plugins/aegisops-harness/codex/skills/**, tests/test_codex_adapter.py

## T5: Document operator recovery
Blocked by: T4
Covers: CAB-4
- [ ] CODEX.md documents manual recovery plus hook trust review
Test: python3 -m unittest discover -s tests -p test_codex_adapter.py -k test_cab_4
Files: CODEX.md, tests/test_codex_adapter.py
