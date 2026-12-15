# SPEC: Optional Harness OpenTelemetry tracing

## Goal
Expose safe, portable CLI and verification traces for both runtime adapters without affecting the deterministic lifecycle engine.

## Context
- Both adapters invoke the shared Python 3.9+ AIDLC engine; verification tiers produce existing exit codes, findings and JUnit summaries.
- The receiver contract is [OTLP/HTTP](https://opentelemetry.io/docs/specs/otlp/) with the [trace endpoint](https://opentelemetry.io/docs/specs/otel/protocol/exporter/) and optional version 00 [trace context](https://www.w3.org/TR/trace-context/).
- Assumption: the operator controls the receiver, network, access and retention (source: [telemetry guide](../../telemetry.md)). Use loopback for local tests and HTTPS for remote deployments.

## Constraints
- Preserve stdlib-only installation, CLI output, test commands, policy, proof and gate behavior.
- Trace only parsed shared commands and actual verification tiers; no changes to the six stages.

### Security
The receiver is outside the process. Protect repository data, credentials and the integrity of gate results against unintended export, hostile responses and outages.

- SEC-1. Require explicit opt-in and a complete operator-supplied HTTP(S) trace URL. Reject malformed authorities, credentials, queries and fragments. Follow no redirects, proxy settings or implicit authentication.
- SEC-2. Send only generated IDs (including an optional explicit opaque session ID) or valid parent context, timestamps, fixed operations, enums, numeric totals and outcomes. Exclude user content, paths, identities, raw responses and secrets.
- SEC-3. Limit spans, outstanding sends, response size and caller wait. Drop excess telemetry. Preserve command results, including exceptions. Telemetry cannot serve as gate proof.
- SEC-4. The explicit probe reports receiver acceptance only. Reject ambiguous responses, malformed counts and any rejection. Distinguish warnings from empty partial success without printing receiver text.

## Acceptance Criteria
- [ ] OTL-1: Disabled or invalid configuration sends nothing. Removing the opt-in stops export on the next invocation. Test: test_otl_1_disabled_and_invalid_destination (Verify: test)
- [ ] OTL-2: Root and verification spans use OTLP JSON identifiers, relationships, results and safe JUnit totals without user content (Verify: test)
- [ ] OTL-3: CLI JSON and exit codes are unchanged (Verify: test)
- [ ] OTL-4: Export failure does not affect CLI results. Concurrent commands retain separate contexts and stalled exports have bounded caller wait and worker count. Test: test_otl_4_transport_failure_isolated and concurrency regressions (Verify: test)
- [ ] OTL-5: Optional valid upstream context is linked and unsampled parent suppresses export (Verify: test)
- [ ] OTL-6: Slow tiers retain execution semantics and the span buffer is bounded (Verify: test)
- [ ] OTL-7: Export sends JSON by HTTP POST without implicit proxies or redirects. Validate bounded, unambiguous responses and exercise a time-limited synthetic probe over loopback. Test: test_otl_7_receiver_response_contract and probe regressions (Verify: test)
- [ ] OTL-8: A real Collector accepts the emitted spans and a native Claude and Codex invocation can be observed independently (Verify: manual — run both runtimes against a test Collector and record the actual result)
- [ ] OTL-9: Separate CI starts a real checksum-pinned Collector and verifies decoded span hierarchy, JUnit results, privacy, sampling and outage semantics without altering lifecycle enforcement (Verify: check — run the Collector E2E workflow and inspect its synthetic evidence artifact)

- [ ] OTL-10: An optional nonzero 32-character lowercase hexadecimal session ID is snapshotted and propagated to every span across independently generated traces. Missing or invalid IDs do not affect CLI behavior or export; native runtime IDs are never forwarded. Test: test_otl_10_session_groups_independent_traces_and_all_spans and test_otl_10_missing_or_invalid_session_is_omitted (Verify: test)

## Non-Goals
- Full OpenTelemetry SDK, logs, metrics, LLM tokens/cost, model input/output, native agent hook instrumentation, managed backend configuration, evaluation adapters, durable delivery or automated deployment.
