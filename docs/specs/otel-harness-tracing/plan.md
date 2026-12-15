# PLAN: Optional Harness OpenTelemetry tracing

## Approach
Keep the existing stdlib emitter at the parsed CLI boundary and instrument only actual verification tiers. Validate the whole destination before opening a socket. Preserve the documented HTTP(S) contract for operator-managed Collectors. Reject ambiguous host encodings, empty or zero ports and URL delimiters that introduce hidden metadata.

Decode bounded UTF-8 JSON with duplicate-key detection. Accept an empty success message and canonical zero rejection counts. Surface warning presence alone. Use a per-process limit on in-flight sends and a deadline for the caller, including the diagnostic. Exercise independent command contexts under contention.

## Trade-offs
- An in-process daemon worker limits the CLI's wait even when DNS stalls. Python cannot cancel a blocked socket reliably. A finite worker budget bounds resource use until outstanding calls return, dropping excess exports. The explicit probe must report failure if capacity or time runs out.
- Keep operator-selected HTTP for existing private receivers. It provides no confidentiality. Use loopback for tests and TLS for remote routing. Provider credentials belong outside this process.
- Check real runtime invocations separately from synthetic CI. A generated parent ID correlates a run with a decoded span. A runtime label alone proves nothing. Keep native transcripts, hook payloads and local configuration out of CI artifacts.

## Files Affected
- `plugins/aegisops-harness/scripts/aidlc_lib/telemetry.py` and `tests/test_telemetry.py` for validation and bounded export.
- Existing `plugins/aegisops-harness/scripts/aidlc.py` and `plugins/aegisops-harness/scripts/aidlc_lib/commands.py` for regression coverage.
- `docs/telemetry.md` and this spec's `runtime-checks.md` for instructions and sanitized observations.
- Exercise `tools/otel-smoke.py`, `tools/otel-collector-e2e.py` and the existing Collector workflow unchanged.

## Sequencing
Run T1 through T3 against the prototype, first proving the identified gaps. Repeat the Collector check and independently observe each trusted plugin in an isolated synthetic repository. Require real skill selection, hook execution and matching Collector output before closing native verification. Run the pinned suite and fresh review on the final code. Keep the PR draft while any required check remains open.
