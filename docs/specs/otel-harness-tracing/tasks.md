# Tasks

## T1: Optional transport and context
Blocked by: none
Covers: OTL-1, OTL-4, OTL-5, OTL-7
Test: true
Files: plugins/aegisops-harness/scripts/aidlc_lib/telemetry.py, tests/test_telemetry.py
- [ ] Review and prove opt-in, validation, sampling, failure isolation and transport

## T2: Shared CLI and verification spans
Blocked by: T1
Covers: OTL-2, OTL-3, OTL-6
Test: true
Files: plugins/aegisops-harness/scripts/aidlc.py, plugins/aegisops-harness/scripts/aidlc_lib/commands.py, tests/test_telemetry.py
- [ ] Prove safe spans and unchanged CLI/verification behavior

## T3: Collector and native runtime smoke
Blocked by: T2
Covers: OTL-8
Test: false
Files: docs/telemetry.md, README.md, tools/otel-smoke.py (new)
- [ ] Run a real Collector and both trusted plugins, document observed results and independent review

## T4: Automated Collector E2E
Blocked by: T2
Covers: OTL-9
Test: false
Files: tools/otel-collector-e2e.py (new), .github/workflows/otel-integration.yml (new), docs/telemetry.md
- [ ] Run the workflow and inspect its synthetic evidence; retain the existing lifecycle gate
