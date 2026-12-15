# PLAN: Native agent observations

## Approach
Build an isolated Codex compatibility distribution from the tracked plugin. Leave the existing portable and Claude sources intact. Inspect installed skill paths and hook status through the app server. Require manual trust of the test installation.

Run a separate opt-in, single-turn observer on a copy of the CLI JSONL stream. Translate Claude tool_use/tool_result blocks and Codex command item pairs into bounded child spans. Use monotonic receipt times for elapsed intervals. Take counters only from the terminal usage event. Keep cached reads, writes and reasoning distinct. Prefer reported USD, otherwise apply explicit decimal rates per million tokens to nonoverlapping categories. Reuse the shared emitter and sampling rules. Never forward event content.

## Trade-offs
Stream observation avoids reading private transcripts or changing enforcement hooks. It measures observed durations and cannot infer individual provider request latency. Separate packaging avoids portable manifest precedence at the cost of refreshing the local bundle after updates.

## Files Affected
- `tools/package-codex.py`
- `tests/test_native_telemetry.py`
- `CODEX.md`
- `plugins/aegisops-harness/scripts/aidlc_lib/native.py`
- `tools/otel-native.py`
- `docs/telemetry.md`
- `docs/specs/otel-harness-tracing/runtime-checks.md`

## Sequencing
T1 Native Codex bundle → T2 Observe native events → T3 Usage accounting → T4 Native verification. Run the pinned suite and independent review on the final diff.
