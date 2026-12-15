# Provider checks on 2026-12-15

Ran `python3 tools/otel-provider-e2e.py --collector /path/to/otelcol-contrib` with Collector Contrib 0.167.0 on macOS arm64. The synthetic receivers observed separate credentials, correct paths, preserved tier relationships and agent usage. Redirect responses at either receiver produced no second request or credential crossover.

With `--live-langfuse` on the isolated loopback stack, Langfuse 4.98.0 returned the following observations from its v2 API for the synthetic project `pr35`.

| Trace | Operation | Exit |
| --- | --- | --- |
| `6e7a8746c23e77f9f5bb4e5ed154f85c` | aegisops.aidlc.verify | 0 |
| `9b12cb21413821389ebfa49adc870232` | aegisops.aidlc.verify | 1 |

LangSmith received no live traffic. Operator authorization covers offline contract checks only.

After the operator inspected the results and authorized teardown on 2026-12-15, the dedicated Compose project was removed with its volumes. Docker reported zero remaining containers, volumes and networks for the project. The loopback listener was closed and temporary login and credential files were removed.
