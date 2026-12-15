# Tasks

## T1: Native Codex bundle
Blocked by: none
Covers: NAT-1
Test: python3 -m unittest discover -s tests -p test_native_telemetry.py -k nat_1
Files: tools/package-codex.py, tests/test_native_telemetry.py, CODEX.md
- [x] Install the bundle in a clean test profile. Discover the generated skills plus three adapter hooks.

## T2: Observe native events
Blocked by: T1
Covers: NAT-2, NAT-5
Test: python3 -m unittest discover -s tests -p test_native_telemetry.py -k nat_2 -k nat_5
Files: plugins/aegisops-harness/scripts/aidlc_lib/native.py, tools/otel-native.py, tests/test_native_telemetry.py
- [ ] Check timed tool pairs and sanitized failures.
- [ ] Bound input, state and exported data.
- [ ] Verify isolation, rollback and parent sampling.

## T3: Usage accounting
Blocked by: T2
Covers: NAT-3, NAT-4
Test: python3 -m unittest discover -s tests -p test_native_telemetry.py -k nat_3 -k nat_4
Files: plugins/aegisops-harness/scripts/aidlc_lib/native.py, tests/test_native_telemetry.py, docs/telemetry.md
- [ ] Check both runtime token conventions, rate arithmetic, missing data and zero.

## T4: Native verification
Blocked by: T3
Covers: NAT-6
Test: python3 tools/otel-smoke.py
Files: docs/specs/otel-harness-tracing/runtime-checks.md, docs/telemetry.md
- [ ] Record real trusted runs with matching agent and tool observations. No synthetic substitutions.
