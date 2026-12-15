# PLAN: Optional Harness OpenTelemetry tracing (draft)

## Approach
Use a minimal opt-in OTLP/HTTP JSON emitter in the shared CLI and decorate the actual pinned/slow tier execution. Allow only bounded, fixed metadata. Preserve the existing verification proof. Use an operator-controlled Collector for vendor-specific routing.

## Trade-offs
- Stdlib-only implementation vs additional SDK dependency: preserves plugin install contract; implements only a narrow subset of OTLP. A full SDK and runtime hooks remain follow-up work.
- Bounded best-effort export vs delivery guarantees: drop telemetry instead of blocking engineering work.

## Files Affected
- plugins/aegisops-harness/scripts/aidlc_lib/telemetry.py (new)
- plugins/aegisops-harness/scripts/aidlc.py
- plugins/aegisops-harness/scripts/aidlc_lib/commands.py
- tests/test_telemetry.py (new)
- docs/telemetry.md (new)
- tools/otel-smoke.py (new)
- tools/otel-collector-e2e.py (new)
- .github/workflows/otel-integration.yml (new; explicitly authorized separate CI workflow)
- README.md

## Sequencing
Review spec and plan, run regression tests, confirm protocol compatibility with a real Collector and both live runtimes, independently review, then complete verified/integrate stages. The draft prototype is not approval or evidence.
