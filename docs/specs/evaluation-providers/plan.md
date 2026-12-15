# PLAN: Deterministic evaluation providers

## Approach
Use a standalone diagnostic that accepts a provider-specific run reference and a structured AIDLC verify result. Check the result and the stored operation before submitting. Map only valid success or failure to a fixed numeric score. Use a stable ID per provider, project and run, with the operation start as the Langfuse timestamp. Check existing feedback before writing, then poll by ID under a deadline. Fail on mismatch. Use the routing client for authenticated HTTP and timeout handling. Disable LangSmith feedback retention upgrades.

## Trade-offs
External scoring is explicitly invoked. The caller controls local inputs and these are not independent attestation. Stable identifiers limit duplicate effects across processes, while uncertain delivery remains unconfirmed until read back. Avoid re-posting on a timeout or partial response.

## Files Affected
- `tools/otel_evaluation.py`
- `tests/test_evaluation_providers.py`
- `tools/otel-evaluate.py`
- `docs/telemetry.md`
- `docs/specs/evaluation-providers/runtime-checks.md`

## Sequencing
T1 Outcome mapping → T2 Bind scores to provider subjects → T3 Handle uncertain writes → T4 Check live scores. Run the pinned suite and independent review on the final diff.
