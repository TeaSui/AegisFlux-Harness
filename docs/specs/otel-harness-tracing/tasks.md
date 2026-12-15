# Tasks

## T1: Destination and receiver validation
Blocked by: none
Covers: OTL-1, OTL-7
Test: python3 -m unittest discover -s tests -p test_telemetry.py -k otl_1 -k otl_7
Files: plugins/aegisops-harness/scripts/aidlc_lib/telemetry.py, tests/test_telemetry.py
- [x] Invalid destinations cause zero sends. Valid loopback HTTP and HTTPS remain supported.
- [x] Duplicate keys, malformed counts or oversized replies cannot produce a successful probe. Empty success remains valid.

## T2: Bounded delivery under failure
Blocked by: T1
Covers: OTL-4, OTL-5
Test: python3 -m unittest discover -s tests -p test_telemetry.py -k otl_4 -k otl_5
Files: plugins/aegisops-harness/scripts/aidlc_lib/telemetry.py, tests/test_telemetry.py, docs/telemetry.md
- [x] A blocked sender cannot exhaust worker capacity or hold the caller past the wait budget. The probe reports failure.
- [x] Independent commands preserve separate parent contexts, sampling decisions and original outcomes under failure.

## T3: CLI and tier compatibility
Blocked by: T2
Covers: OTL-2, OTL-3, OTL-6
Test: python3 -m unittest discover -s tests -p test_telemetry.py -k otl_2 -k otl_3 -k otl_6
Files: plugins/aegisops-harness/scripts/aidlc.py, plugins/aegisops-harness/scripts/aidlc_lib/commands.py, tests/test_telemetry.py
- [x] Regressions compare wire metadata with the allowlist. Both tier results, span cap and CLI behavior match the uninstrumented path.

## T4: Real Collector transport
Blocked by: T3
Covers: OTL-9
Test: python3 tools/otel-collector-e2e.py --collector otelcol-contrib --evidence-dir "$(mktemp -d)/evidence"
Files: tools/otel-collector-e2e.py, docs/specs/otel-harness-tracing/runtime-checks.md
- [x] Verify the pinned Collector locally. Inspect the branch workflow artifact for the tested revision, including privacy and outage results.

## T5: Native runtime observation
Blocked by: T3
Covers: OTL-8
Test: python3 tools/otel-smoke.py
Files: docs/telemetry.md, docs/specs/otel-harness-tracing/runtime-checks.md
- [ ] A trusted Claude Code plugin invokes status with observed hooks and a matching decoded span.
- [ ] An installed, trusted Codex adapter selects the skill with observed hooks and a different matching span.
- [ ] Record versions, revision, sanitized observations and any verification limits. Keep native payloads private.

## T6: Optional session correlation
Blocked by: T3
Covers: OTL-10
Test: python3 -m unittest discover -s tests -p 'test*telemetry.py' -k session
Files: plugins/aegisops-harness/scripts/aidlc_lib/telemetry.py, tests/test_telemetry.py, tests/test_native_telemetry.py
- [ ] Valid session IDs propagate to each span across independent traces. Invalid IDs are omitted.
- [ ] Native observer sessions never supply the exported ID.

## T7: Provider relay validation
Blocked by: T6
Covers: OTL-10
Test: python3 -m unittest discover -s tests -p test_telemetry_providers.py -k session
Files: tools/otel_providers.py, tests/test_telemetry_providers.py
- [ ] The relay preserves validated session metadata and rejects invalid values.

## T8: Local Langfuse session readback
Blocked by: T7
Covers: OTL-10
Test: python3 tools/otel-provider-e2e.py --collector otelcol-contrib --live-langfuse "$(mktemp -d)/bindings"
Files: tools/otel-provider-e2e.py, docs/telemetry.md, docs/specs/otel-harness-tracing/runtime-checks.md
- [ ] The real Collector reaches both offline routes.
- [ ] Confirm two distinct synthetic trace IDs under one session in disposable local Langfuse. Record the result before teardown.
