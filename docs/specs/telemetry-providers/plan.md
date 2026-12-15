# PLAN: Collector routing and provider readback

## Approach
Generate a dedicated Collector configuration for chosen providers. Bind OTLP/HTTP to loopback. Restrict eligible operations and metadata with Collector filters. Keep authentication in Collector environment references. Use a separate stdlib readback client configured with an explicit origin, project and provider-specific runtime credentials. Accept only provider HTTPS origins or a literal loopback fixture. Reject redirects, implicit proxies, oversized responses and cross-project data. Exercise a pinned real Collector with isolated receiving servers, then local Langfuse.

## Trade-offs
Collector routing centralizes exporter credentials. The standalone diagnostic requires explicit credentials for readback. This keeps the lifecycle engine independent from service availability. No automatic retries of exports. A deadline limits polling for asynchronous ingestion.

## Files Affected
- `tools/otel-providers.py`
- `tools/otel_providers.py`
- `tests/test_telemetry_providers.py`
- `tools/otel-provider-e2e.py`
- `docs/telemetry.md`
- `docs/specs/telemetry-providers/runtime-checks.md`

## Sequencing
T1 Generate isolated routes → T2 Check stored operations → T3 Exercise real export. Run the pinned suite and independent review on the final diff.
