# Tasks

## T1: Generate isolated routes
Blocked by: none
Covers: TPR-1
Test: python3 -m unittest discover -s tests -p test_telemetry_providers.py -k tpr_1
Files: tools/otel-providers.py, tools/otel_providers.py, tests/test_telemetry_providers.py
- [x] Validate provider selection, destinations and auth references. No credentials in configuration output.

## T2: Check stored operations
Blocked by: T1
Covers: TPR-3, TPR-5
Test: python3 -m unittest discover -s tests -p test_telemetry_providers.py -k tpr_3 -k tpr_5
Files: tools/otel_providers.py, tools/otel-providers.py, tests/test_telemetry_providers.py
- [x] Reject missing or mismatched results. Bound read time and body size. Exercise offline LangSmith.

## T3: Exercise real export
Blocked by: T2
Covers: TPR-2, TPR-4
Test: python3 tools/otel-provider-e2e.py --collector otelcol-contrib
Files: tools/otel-provider-e2e.py, docs/telemetry.md, docs/specs/telemetry-providers/runtime-checks.md
- [ ] Check the two routes and failure isolation on synthetic receivers.
- [ ] Read back a synthetic operation in disposable Langfuse. Remove test resources after the evaluation check.
