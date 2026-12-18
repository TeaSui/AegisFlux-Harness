## T1: Normalize the instruction library
Blocked by: none
Covers: FMT-1, FMT-2
- [x] Clean plugin passes structure checks.
- [x] Broken headings, lessons and command metadata produce file-specific errors.
Test: python3 -m unittest discover -s tests -p test_check_setup.py -k test_fmt
Files: plugins/aegisops-harness/**, tools/check-setup.py, tests/test_check_setup.py

## T2: Check hook manifests
Blocked by: T1
Covers: FMT-3
- [x] Both hosts reject missing tool matchers and invalid timeouts.
Test: python3 -m unittest discover -s tests -p test_check_setup.py -k test_fmt_3
Files: tools/check-setup.py, tests/test_check_setup.py

## T3: Publish the generated forms
Blocked by: T1
Covers: FMT-4, FMT-5
- [x] Codex uses its own reviewer commands and rule locations.
- [x] Sync preserves team text byte-for-byte and refuses ambiguous markers.
- [x] Approval plus the two documentation commands have explicit invocation policies.
Test: python3 -m unittest discover -s tests -p test_codex_adapter.py -k test_fmt
Files: plugins/aegisops-harness/**, tools/map.py, tests/test_codex_adapter.py
