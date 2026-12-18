## T1: Check the three installations
Blocked by: none
Covers: HST-1
- [x] Compare skill sets and shared engine behavior, including rejection before approval.
Test: python3 -m unittest discover -s tests -p test_shared_host_adapters.py -k test_hst_1
Files: tests/test_shared_host_adapters.py, evals/runtimes/run.py

## T2: Check hook decisions and native dispatch
Blocked by: T1
Covers: HST-2, HST-3
- [ ] Check permitted and denied edits.
- [ ] Check document-bound approvals.
Test: python3 -m unittest discover -s tests -p test_shared_host_adapters.py -k registered -k approval
Files: tests/test_shared_host_adapters.py, plugins/aegisops-harness/hooks/**, adapters/qoder/hooks/**

## T3: Record native hook evidence
Blocked by: T1
Covers: HST-5
- [ ] Record the observed native events per host and flag missing signals.
Test: python3 evals/runtimes/hook_cli.py
Files: evals/runtimes/**, docs/specs/shared-host-adapters/runtime-checks.md

## T4: Enforce the feature lifecycle
Blocked by: T2, T3
Covers: HST-4
- [ ] Check branch selection, stage failure and fresh JUnit evidence.
- [ ] Confirm the current branch selects shared-host-adapters in the real CI command.
Test: python3 -m unittest discover -s tests -p test_shared_host_adapters.py -k test_hst_4
Files: tests/test_shared_host_adapters.py, docs/specs/shared-host-adapters/**
