# SPEC: Optional Harness OpenTelemetry tracing

## Goal
Expose safe, portable CLI and verification traces for both runtime adapters without affecting the deterministic lifecycle engine.

## Context
- Both adapters invoke the shared Python 3.9+ AIDLC engine; verification tiers produce existing exit codes, findings and JUnit summaries.
- OTLP enables routing through an operator-controlled Collector. Assumption: the operator can configure a compatible HTTP receiver (source: OpenTelemetry protocol).

## Constraints
- Preserve stdlib-only installation, CLI output, test commands, policy, proof and gate behavior.
- Trace only parsed shared commands and actual verification tiers; no changes to the six stages.

### Security
Telemetry crosses a trust boundary. Controls: explicit opt-in and validated destination; fixed schema without user content; no redirect, implicit proxy or auth; bounded, best-effort export; operator controls destination, TLS, access and retention. No telemetry counts as gate proof.

## Acceptance Criteria
- [ ] OTL-1: Disabled or invalid configuration sends nothing (Verify: test)
- [ ] OTL-2: Root and verification spans use OTLP JSON identifiers, relationships, results and safe JUnit totals without user content (Verify: test)
- [ ] OTL-3: CLI JSON and exit codes are unchanged (Verify: test)
- [ ] OTL-4: Export failure does not affect CLI results (Verify: test)
- [ ] OTL-5: Optional valid upstream context is linked and unsampled parent suppresses export (Verify: test)
- [ ] OTL-6: Slow tiers retain execution semantics and the span buffer is bounded (Verify: test)
- [ ] OTL-7: Export sends JSON by HTTP POST without implicit proxies or redirects; validates bounded receiver responses and exercises real loopback HTTP with a synthetic probe (Verify: test)
- [ ] OTL-8: A real Collector accepts the emitted spans and a native Claude and Codex invocation can be observed independently (Verify: manual — run both runtimes against a test Collector and record the actual result)
- [ ] OTL-9: Separate CI starts a real checksum-pinned Collector and verifies decoded span hierarchy, JUnit results, privacy, sampling and outage semantics without altering lifecycle enforcement (Verify: check — run the Collector E2E workflow and inspect its synthetic evidence artifact)

## Non-Goals
- Full OpenTelemetry SDK, logs, metrics, LLM tokens/cost, model input/output, native agent hook instrumentation, managed backend configuration, evaluation adapters, durable delivery or automated deployment.
