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

## Group traces into sessions

Generate an opaque ID once per logical workflow or conversation and reuse it
for its related CLI commands and native-agent turns:

```bash
export AEGISOPS_SESSION_ID="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
python3 plugins/aegisops-harness/scripts/aidlc.py status --json
python3 plugins/aegisops-harness/scripts/aidlc.py status --json
unset AEGISOPS_SESSION_ID
```

Only a nonzero 32-character lowercase hexadecimal ID is accepted; missing or
invalid values are ignored without affecting export or command results. Do not
use credentials, user identifiers, paths or raw runtime session/thread IDs.
The session is snapshotted at root creation and added as the OTLP `session.id`
attribute to every emitted span, including native tools, verification tiers,
and probes when the variable is set. Each independent trace retains its own
trace ID. The provider relay preserves this validated field, and
[Langfuse maps it to a session](https://langfuse.com/integrations/native/opentelemetry#propagating-attributes).
Start a new ID for an unrelated workflow or unset the variable to stop grouping.
The optional local Langfuse integration test reads two distinct traces back
through the v2 Observations API using their shared session ID.

## Receiver smoke test

With the Collector running and the same environment variables set:

```bash
python3 tools/otel-smoke.py
```

The diagnostic sends one synthetic span (no repository or user data) and reports a trace ID plus whether the receiver returned partial success. Exit 0 means an HTTP 200 JSON response with no rejected spans; exit 1 means no confirmed acceptance. A partial-success warning with zero rejected spans is reported separately; an empty partialSuccess message with zero rejected spans and no warning is full success. This is receiver acceptance only, not proof of downstream persistence. To verify the live CLI, run the status command above and inspect its span in the Collector or trace backend. A real Claude/Codex runtime test still requires installing and trusting the plugin in both runtimes.

Normal telemetry drops a failed export without changing the gate exit. The diagnostic fails on duplicate JSON keys, invalid UTF-8, malformed rejection counts, responses over 64 KiB or unconfirmed delivery. Neither path prints receiver text.

Both paths wait up to 750 ms for a sender. A stalled DNS lookup or socket can outlive the wait. Each process permits four in-flight sends, including timed-out workers, and releases each slot only after the sender exits. At capacity normal commands drop the export immediately and the diagnostic reports failure.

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
- Resource service.name is `aegisops-harness`. Root attributes include command and the explicit runtime enum, plus an optional opaque session ID propagated to all spans. Up to 128 spans per command; later spans are dropped, not test execution.

## Observe one native turn

With the local trace environment above, send a **copy** of a fresh JSONL stream to the standalone observer. For example, in Bash with a synthetic project, use one of the following. The subshell returns the original CLI status. The CLI stream remains visible to the caller and can contain sensitive text. Keep it out of CI artifacts, logs and external services.

```bash
( claude -p '/aegisops-harness:aidlc' --plugin-dir "$PWD/plugins/aegisops-harness" --verbose --output-format stream-json | tee >(python3 tools/otel-native.py claude); exit "${PIPESTATUS[0]}" )
( codex exec --json '$aidlc' | tee >(python3 tools/otel-native.py codex); exit "${PIPESTATUS[0]}" )
```

For a plugin check, verify that the agent, tool and CLI status spans all reach the receiver. The agent shell may omit settings inherited by the outer process. In a disposable repository, choose a fresh sampled parent and give the skill the same four settings on its status invocation. For example, the invocation below uses a synthetic parent and a loopback endpoint. Replace the IDs for every independent run. Never put credentials or private service URLs in the prompt. Running the command by hand tests only the CLI.

```bash
env AEGISOPS_TELEMETRY=1 AEGISOPS_RUNTIME=claude \
  AEGISOPS_TRACEPARENT=00-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa-1111111111111111-01 \
  OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=http://127.0.0.1:4318/v1/traces \
  python3 "$CLAUDE_PLUGIN_ROOT/scripts/aidlc.py" status
```

The observer consumes one fresh, single-turn stream. Do not resume a session or combine runs. It records an agent span and matched tool intervals using event arrival times. This measures observed wall time, including scheduling delays. It cannot measure the provider's internal inference time. The shared CLI and observer can use the same sampled parent. The observer discards mixed or incomplete turns, malformed JSON, records over 256 KiB, streams over 16 MiB or 4096 records, and tool pairs beyond 127. It drains the stream even when disabled.

Final usage is counted once. Input includes cache reads and writes, reasoning is included in output. A valid Claude runtime USD estimate takes priority. The observer rejects counters from the wrong runtime and counts [Codex cache writes](https://github.com/openai/codex/blob/main/codex-rs/exec/src/exec_events.rs) separately when reported. A duplicate tool ID invalidates that observation. Removing opt-in or changing the endpoint during a turn suppresses its export. For a known single pricing tier, optionally set `AEGISOPS_USD_PER_MILLION` to an operator-supplied JSON object with numeric USD rates for `input` (uncached), `output`, `read` and `write`. Input and output rates are required, as is a rate for each nonzero cache category. No bundled prices or live lookup. Estimates are labeled by source. Missing usage or rates leave an unknown cost absent. Omit the rate card when different prices apply within a turn.

## Privacy and reliability

Default off. Export requires explicit opt-in and a valid destination. No source code, prompts, user text, command strings, repository paths, approval identities, test names, findings, secrets or output tails are serialized. Export is best effort with no retry, durable buffer or stdout/stderr changes. Telemetry cannot establish audit or verification evidence. Configure access controls, TLS and retention on the Collector and backend. Plain HTTP remains supported for compatibility and exposes spans to the network. Use it only for local trusted receivers. The operator controls the destination and local environment. Do not enable in CI unless explicitly authorized.

Protocol reference: https://opentelemetry.io/docs/specs/otlp/ ; https://opentelemetry.io/docs/specs/otel/protocol/exporter/ .

Verification: `python3 -m unittest discover -s tests -p 'test_telemetry.py'` includes actual subprocess/loopback HTTP tests (not a Collector); run the full pinned suite and a real Collector smoke test before release.

## Route a dedicated Collector

In an isolated operator process set `AEGISOPS_TELEMETRY=1` plus settings for **only** the selected projects. Use a secret manager. Do not source provider keys into the shell running the agent or verification commands.

| Provider | Operator process settings |
| --- | --- |
| [Langfuse](https://langfuse.com/integrations/native/opentelemetry) | `LANGFUSE_ENDPOINT` (cloud origin or local test origin), `LANGFUSE_PROJECT` (project ID), `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` |
| [LangSmith](https://docs.langchain.com/langsmith/trace-with-opentelemetry) | `LANGSMITH_ENDPOINT` (API origin), `LANGSMITH_PROJECT` (name), `LANGSMITH_API_KEY` (scoped to that workspace) |

The relay checks the Langfuse project associated with the scoped key and resolves an existing LangSmith project by exact name before starting. All selected projects must pass this check before the Collector opens its listener. If one project is unavailable, restart with only the available destination. Once started, each provider has four sender slots and its own queue. The LangSmith readback also requires that project UUID. Use a supported HTTPS origin from [the transport](../tools/otel_providers.py), with no path or trailing slash. The only HTTP option is `http://127.0.0.1:PORT` for disposable fixtures with disposable keys. Never use production credentials on a test receiver.

```bash
python3 tools/otel-providers.py --collector /absolute/path/to/otelcol-contrib langfuse
```

Add `langsmith` to select both. The Collector listens on 127.0.0.1 port 4318 by default. It uses independent bounded exporter queues with no retries. Its environment contains a temporary relay credential and no provider keys. The local relay reconstructs a restricted span schema, attaches only the destination's credentials and refuses redirects. Keep this receiver on a trusted single-user host. Another local process can inject synthetic spans. Queue acceptance does not prove storage. Stop the process with Ctrl-C and unset the opt-in in the client to roll back.

For a fresh trace containing exactly one verification, confirm the stored result with `python3 tools/otel-providers.py --check-trace TRACE_ID langfuse`. For LangSmith also supply `--run RUN_UUID --project-id PROJECT_UUID`. Check the provider's actual UUIDs. The mapped trace ID and gate exit must agree with the selected run. LangSmith is covered offline only.

```bash
python3 tools/otel-provider-e2e.py --collector /absolute/path/to/otelcol-contrib
```

This requires Collector Contrib 0.167.0 and starts private test receivers and exercises routing without project credentials. To include a disposable **local** Langfuse v4 test, run it in the operator process with `--live-langfuse "$scratch/verification"` pointing to a new directory. It runs an isolated synthetic fixture in a clean environment and emits two local result files for the score test. The endpoint must be literal loopback.

## Publish an evaluation

The optional diagnostic consumes a bounded record on stdin. Use the provider-specific operator environment above. It checks a stored verification against the caller's structured result before publishing. The result is local input, not an attestation. Use a fresh 32-character lowercase hexadecimal trace ID for each sampled invocation. Keep the exact trace with its original `verify --json` result in the same trusted pipeline. Do not reuse a parent trace containing another verification.

```bash
python3 tools/otel-evaluate.py langfuse < "$scratch/verification/run0.json"
python3 tools/otel-evaluate.py langfuse < "$scratch/verification/run1.json"
```

The envelope contains `trace` and `outcome`. The outcome needs the original command, exit, passes, command_exit and JUnit summary including cases, passed, failed and unreadable. Include slow_exit when configured, with null if the fast tier failed before the slow tier ran. The stored root must have matching pinned and, when run, slow child operations with distinct IDs, matching tier exits and readable per-tier counts that add up to the submitted JUnit totals. A retained fast-tier report alone cannot justify a score when the slow tier also ran. Timeouts and malformed tier exits are skipped. LangSmith feedback binds both run_id and session_id to the checked project. Langfuse readback checks the original observation timestamp. Do not save or forward output_tail, findings or private test names. The client publishes a fixed numeric `aegisops.verify.passed` value with the stored subject and deterministic score ID. For an authorized LangSmith project use `langsmith --run RUN_UUID --project-id PROJECT_UUID` with the corresponding trace. Live LangSmith behavior is unverified.

Only `verified` exits 0. Disabled or incomplete input is skipped. A queued response is provisional. A rejected or unconfirmed request may require investigation. Check storage before any manual replay. The client polls for at most 12 seconds after acceptance. It never automatically retries a write or changes the verification exit. A 401 or 403 at submission is a rejection. If readback fails after a write, check the provider before replaying. The ID is stable across invocations, while the local concurrency guard covers only the current process. See [Langfuse scores](https://langfuse.com/docs/evaluation/evaluation-methods/scores-via-sdk) and [LangSmith feedback](https://docs.langchain.com/langsmith/attach-user-feedback).
