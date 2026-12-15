# SPEC: Collector routing to observability providers

## Goal
Route safe Harness traces to operator-selected Langfuse and LangSmith projects. Distinguish each provider's persistence from Collector acceptance.

## Context
- [Langfuse OTLP](https://langfuse.com/integrations/native/opentelemetry) uses Basic authentication and the trace path `/api/public/otel/v1/traces`. Verify persistence through [v2 observations](https://cloud.langfuse.com/generated/api/openapi.yml) filtered by trace ID, requesting core and basic fields.
- [LangSmith OTLP](https://docs.langchain.com/langsmith/trace-with-opentelemetry) uses `/otel/v1/traces`, `x-api-key` and `Langsmith-Project`. [Run lookup](https://api.smith.langchain.com/openapi.json) uses the actual run UUID and project identity.
- The operator approved local disposable Langfuse with synthetic data, offline LangSmith until credentials are available and Collector-managed routing. Live LangSmith remains unverified until separately exercised.

## Constraints
Keep the [CLI emitter](../otel-harness-tracing/spec.md) vendor-neutral. Allow independent destinations with explicit configuration. Include reproducible configuration validation and a synthetic test. No changes to the pinned suite or shared CI credentials.

### Security
Protect project keys and trace contents from misrouting, response disclosure and inherited environments.
- SEC-1. Keep credentials in a trusted Collector or separate diagnostic process only. Never interpolate them into command arguments, repo files, test children, spans or logs.
- SEC-2. Use explicit destinations, TLS with certificate validation outside loopback and no redirects or implicit proxy. Bind test receivers to loopback. Forward only allowlisted Harness metadata.
- SEC-3. Bound queueing, attempts, time and memory. Keep failure independent of gate outcomes. A receipt cannot prove trace persistence.

## Acceptance Criteria
- [ ] TPR-1: Validate opt-in routing with isolated credentials and only the selected endpoint, header names and trace path per provider. Test: test_tpr_1_routing
- [ ] TPR-2: A pinned Collector sends synthetic traces to independent test receivers. Confirm auth isolation, names, parentage, usage fields where present and no private payloads. One failing receiver cannot redirect or block the other (Verify: check — inspect local Collector integration results)
- [ ] TPR-3: Wrong or missing trace, wrong project, auth failure, outage, excessive payload, deadline and concurrency yield bounded sanitized results. Removing routing stops new exports. Test: test_tpr_3_readback
- [ ] TPR-4: Match a real synthetic trace ID, operation and project in local Langfuse after Collector ingestion. Record exact versions and remove the test stack (Verify: manual — inspect observations through the local API)
- [ ] TPR-5: Validate LangSmith headers, route and run lookup against an offline contract fixture. Require a separately reported readback for any claim of live persistence. Test: test_tpr_5_langsmith

## Non-Goals
- Production deployment, automated provisioning of remote projects and secret storage in the Harness (added). Scores have a separate [contract](../evaluation-providers/spec.md).
