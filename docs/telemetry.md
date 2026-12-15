# OpenTelemetry tracing (experimental)

This optional stdlib trace emitter instruments the shared AIDLC CLI used by Claude Code and Codex. It emits OTLP/HTTP JSON traces, not a full OpenTelemetry SDK. It does not change any proof, hook, gate, test command or exit code. Disable it by unsetting `AEGISOPS_TELEMETRY`.

## Enable locally

Start an OpenTelemetry Collector with an OTLP HTTP receiver. Example local-only configuration (debug output is for development, not production):

```yaml
receivers:
  otlp:
    protocols:
      http:
        endpoint: 127.0.0.1:4318
processors:
  batch:
exporters:
  debug:
    verbosity: basic
service:
  pipelines:
    traces:
      receivers: [otlp]
      processors: [batch]
      exporters: [debug]
```

```bash
export AEGISOPS_TELEMETRY=1
export OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=http://127.0.0.1:4318/v1/traces
export AEGISOPS_RUNTIME=codex  # or claude; omit when unknown
python3 plugins/aegisops-harness/scripts/aidlc.py status --json
```

The endpoint must be a complete HTTP(S) URL with a path, without userinfo, query or fragment. Use HTTPS and a trusted private Collector for remote export. This minimal emitter intentionally does not use implicit proxy, OTLP headers, redirects, retries, OTLP/gRPC or the generic endpoint variable. Configure backend authentication in the Collector, not the Harness. Runtime is an explicit opt-in label, not automatic discovery. An optional `AEGISOPS_TRACEPARENT` (W3C version 00) links to an upstream sampled trace; an unsampled parent suppresses export.

## Receiver smoke test

With the Collector running and the same environment variables set:

```bash
python3 tools/otel-smoke.py
```

The diagnostic sends one synthetic span (no repository or user data) and reports a trace ID plus whether the receiver returned partial success. Exit 0 means an HTTP 200 JSON response with no rejected spans; exit 1 means no confirmed acceptance. A partial-success warning with zero rejected spans is reported separately; an empty partialSuccess message with zero rejected spans and no warning is full success. This is receiver acceptance only, not proof of downstream persistence. To verify the live CLI, run the status command above and inspect its span in the Collector or trace backend. A real Claude/Codex runtime test still requires installing and trusting the plugin in both runtimes.

Normal telemetry ignores receiver/transport failures, validates the bounded response without logging its text, and never changes a gate exit. The explicit diagnostic is separate and intentionally reports failure.

## Automated Collector E2E (no Docker required)

The separate [otel integration workflow](../.github/workflows/otel-integration.yml) downloads a version- and SHA-256-pinned official Collector Contrib binary on a GitHub-hosted runner. The test launches it on a loopback port and writes decoded OTLP JSON to a fresh evidence directory. It exercises the real shared CLI against an isolated synthetic Git repository, including passing/failing verification, fast/slow tiers, upstream parenting, privacy allowlists, disabled/unsampled tracing and Collector outage. It does not touch the repository lifecycle gate or contact external observability services. The CI artifact contains only synthetic spans, Collector logs and the verification summary, retained for seven days.

For local verification (including Codex Desktop's terminal), install an official `otelcol-contrib` binary for your platform, then run from a checkout of the branch:

```bash
python3 tools/otel-collector-e2e.py --collector otelcol-contrib \
  --evidence-dir "$(mktemp -d)/otel-evidence"
```

This is a standalone binary and does not require Docker. A successful result proves the shared CLI transport against that Collector version, not live native Claude/Codex hook execution, Langfuse/LangSmith ingestion or the AIDLC lifecycle status.

## Signals and routing

- One root `aegisops.aidlc.<command>` span per parsed command. Exit 0 is OK; other exit codes are ERROR.
- Child `aegisops.verify.pinned` and `aegisops.verify.slow` spans around each actual tier, with command exit, gate result and numeric JUnit totals if present. A failing finding sets ERROR even if the test command exited 0.
- Resource service.name is `aegisops-harness`. Root attributes include only command and the explicit runtime enum. Up to 128 spans per command; later spans are dropped, not test execution.

Collector routing can send traces to an OTLP-compatible trace store and, after validating each target's ingestion and mapping, to Langfuse or LangSmith. This change does not configure those services, implement their evaluation APIs, or capture agent model requests, token counts, tool calls or prompts. Native runtime hook/agent instrumentation and live end-to-end validation are follow-up work.

## Privacy and reliability

Default off; no network call without explicit opt-in and a valid destination. No source code, prompts, user text, command strings, repository paths, approval identities, test names, findings, secrets or output tails are serialized. Export is best effort with a bounded 750 ms flush, no retry, no durable buffer and no stdout/stderr changes. A Collector outage must never make a failed gate pass or a passing gate fail. Telemetry is not audit or verification evidence. Configure access controls, TLS and retention on the Collector/backend; the destination and local environment remain operator-controlled. Do not enable in CI unless explicitly authorized. The emitter is not a security boundary against a compromised host.

Protocol reference: https://opentelemetry.io/docs/specs/otlp/ ; https://opentelemetry.io/docs/specs/otel/protocol/exporter/ .

Verification: `python3 -m unittest discover -s tests -p 'test_telemetry.py'` includes actual subprocess/loopback HTTP tests (not a Collector); run the full pinned suite and a real Collector smoke test before release.
