# Provider checks on 2026-12-15

Ran `python3 tools/otel-provider-e2e.py --collector /path/to/otelcol-contrib` with Collector Contrib 0.167.0 on macOS arm64. The synthetic receivers observed separate credentials, correct paths, preserved tier relationships and agent usage. Redirect responses at either receiver produced no second request or credential crossover.

With `--live-langfuse` on the isolated loopback stack, Langfuse 4.98.0 returned the following observations from its v2 API for the synthetic project `pr35`.

| Trace | Operation | Exit |
| --- | --- | --- |
| `6e7a8746c23e77f9f5bb4e5ed154f85c` | aegisops.aidlc.verify | 0 |
| `9b12cb21413821389ebfa49adc870232` | aegisops.aidlc.verify | 1 |

LangSmith received no live traffic. Operator authorization covers offline contract checks only.

After the operator inspected the results and authorized teardown on 2026-12-15, the dedicated Compose project was removed with its volumes. Docker reported zero remaining containers, volumes and networks for the project. The loopback listener was closed and temporary login and credential files were removed.

A second disposable instance using the same Langfuse web image (digest `sha256:20a501766b7b0d06e4f6f00482a6481f27d292889749918f8e504ca0041842ed`) exercised project preflight and tier matching with the changes committed in `e722d62`. Both verification roots in [score readback](../evaluation-providers/runtime-checks.md) matched project `pr35`. After readback the project had no remaining containers, volumes, networks, credentials file or listening socket. This run preceded session grouping.

The offline exercise with the changes in `466c870` checked Collector Contrib 0.167.0, held all four Langfuse sender slots and observed a sixth probe at the isolated LangSmith receiver while Langfuse remained at five. With opt-in removed, the next CLI invocation left both counts unchanged.

## Session readback at `130ad01`

Ran `tools/otel-provider-e2e.py` against checksum-verified Collector Contrib 0.167.0 and disposable Langfuse 4.98.0 on loopback. Both offline routes passed, including credential separation, redirects, sender saturation, per-tier LangSmith metadata and opt-out. The Langfuse v2 observations query filtered by synthetic session `b9ee7bf792f8ca5f6ffb0f0758fc9633` returned both verification roots in project `pr35`. All returned observations matched that session and project. The two trace IDs matched the [score readback](../evaluation-providers/runtime-checks.md). LangSmith remained offline.

After readback, Compose teardown removed the isolated containers, volumes and networks. The test listener was closed. The disposable credentials file and the six image references fetched for the test were removed.
