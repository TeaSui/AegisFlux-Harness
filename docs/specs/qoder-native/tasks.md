## T1: Locate the installed plugin
Blocked by: none
Covers: QDR-1
- [x] Session context points to the installed engine in a path containing spaces.
Test: python3 -m unittest discover -s tests -p test_qoder.py -k test_qdr_1
Files: .qoder-plugin/marketplace.json, plugins/aegisops-harness/.qoder-plugin/plugin.json, plugins/aegisops-harness/hooks/session-start.py

## T2: Bind approvals to a prompt
Blocked by: T1
Covers: QDR-2
- [x] Unmatched attempts fail and exactly one concurrent use succeeds.
Test: python3 -m unittest discover -s tests -p test_integrate_gate.py -k ApproveGuardTest
Files: plugins/aegisops-harness/hooks/approval.py, plugins/aegisops-harness/hooks/integrate-gate.py, tests/test_integrate_gate.py

## T3: Route native tool events
Blocked by: T1
Covers: QDR-3
- [x] Ordinary writes pass and protected files are blocked.
Test: python3 -m unittest discover -s tests -p test_qoder.py -k test_qdr_3
Files: plugins/aegisops-harness/hooks/**, tools/check-setup.py, tests/test_qoder.py

## T4: Install persistent rules
Blocked by: T1
Covers: QDR-4
- [x] The project index and team conventions survive sync.
Test: python3 -m unittest discover -s tests -p test_qoder.py -k test_qdr_4
Files: plugins/aegisops-harness/rules/**, plugins/aegisops-harness/scripts/aidlc_lib/commands.py, tests/test_rules.py

## T5: Validate Qoder discovery
Blocked by: T2, T3, T4
Covers: QDR-5
- [x] The isolated CLI installation exposes all plugin skills and the reviewer.
Test: python3 evals/qoder_cli.py
Files: plugins/aegisops-harness/**, evals/qoder_cli.py, README.md
