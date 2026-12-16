## T1: Golden recording of the base behavior
Blocked by: none
Covers: SLM-1..SLM-5
- [x] SLM-1: a test fails when a test function present on the base is missing (`test_slm_1_existing_suite_names_are_all_still_present`)
- [x] SLM-2: the CLI recording replays identically on the unmodified base (`test_slm_2_cli_matches_recording`)
- [x] SLM-3: the hook recording, including the bypass spellings, replays identically on the base (`test_slm_3_hooks_match_recording`)
- [x] SLM-4: the gate recording (`ci`, `check`, each failing gate, onboarding) replays identically on the base (`test_slm_4_gates_match_recording`)
- [x] SLM-5: the public surface list replays identically on the base (`test_slm_5_public_surface_unchanged`)
Test: python3 -m unittest tests.test_slim_golden -v
Files: tests/test_slim_golden.py, tests/golden/slim/**

## T2: Remove the proven candidates, one class per commit
Blocked by: T1
Covers: SLM-6
- [ ] each removed unit has a proof in its commit message (no caller in code, tests, hooks.json, skills, rules, docs, CI; or the exact duplicate that stays)
- [ ] the golden and the whole suite are green after every commit (`python3 tests/junit_runner.py -s tests -o reports/junit.xml`)
- [ ] the Python line count under plugins/ and tools/ is below 4606
Test: python3 -m unittest tests.test_slim_golden -v
Files: tools/check-setup.py, tools/map.py, plugins/aegisops-harness/scripts/aidlc_lib/commands.py

## T3: Report of what stays and why
Blocked by: T2
Covers: SLM-7, SLM-8
- [ ] integrate.md lists, per deletion class, the lines removed with the proof, then the biggest remaining candidates with the reason each stays
- [ ] `git log --oneline origin/main..HEAD` shows one deletion class per commit
Test: python3 tools/check-setup.py
Files: docs/specs/slim-code/integrate.md
