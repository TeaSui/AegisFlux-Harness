# Score readback on 2026-12-15

At `ed738f0`, ran the [local provider E2E](../../telemetry.md#route-a-dedicated-collector) against Collector Contrib 0.167.0 and Langfuse 4.98.0. Ran `python3 tools/otel-evaluate.py langfuse` with the two synthetic result bindings on stdin, then repeated both invocations. All four returned `verified`, exit 0. The v3 scores API returned exactly one numeric `aegisops.verify.passed` score per subject in project `pr35`.

| Trace subject | Gate exit | Value | Score ID |
| --- | --- | --- | --- |
| `50012c9402be6bba2e1b087b56eae548` | 0 | 1 | `1a12afb3-b5cf-5d5f-8e0e-3993dc46d8a3` |
| `a52a89f6d593ad995e240253a94ce18b` | 1 | 0 | `9b1b47a1-85c0-5a4d-9e84-bdecfc966975` |

The first two traces in the [provider check](../telemetry-providers/runtime-checks.md) also had one score each after replay, four total. No LangSmith API calls were made. Provider-side readings cannot establish a lifecycle approval or replace the pinned suite.

The project and child-tier checks committed in `e722d62` were also exercised on a fresh stack. With the synthetic fast and slow results preserved, two submissions followed by two replays all returned `verified`. GET of v3 scores with subject fields returned HTTP 200 and two rows in project `pr35` before teardown.

| Trace subject | Value | Score ID | Stored UTC timestamp |
| --- | --- | --- | --- |
| `901715ad4cdfb2d7ee4ae3b9111f51be` | 1 | `4b93a9a5-2890-5bd0-8fd1-35717953f451` | 2026-12-15T04:52:01.048Z |
| `70c9ca079c293ae84ab01dc3a7269fdc` | 0 | `383a8527-55af-5fbb-892f-4e4afd33514d` | 2026-12-15T04:52:03.568Z |

## Live verification after the JUnit checks at `130ad01`

The [session test](../telemetry-providers/runtime-checks.md) produced new synthetic fast and slow tier evidence. For the failed fast tier, the slow tier was skipped. Running `python3 tools/otel-evaluate.py langfuse` on each saved binding twice returned `verified` with exit 0 four times. The v3 scores API returned HTTP 200 and exactly two matching numeric scores in project `pr35`.

| Trace subject | Gate exit | Value | Score ID |
| --- | --- | --- | --- |
| `a4ed07b285513aabdd293ddab3fbbc77` | 0 | 1 | `4f4562c4-2a08-561e-b3ef-adff1fd134d0` |
| `a135aa1fa62c88cfb8477e25ca9fc5a1` | 1 | 0 | `cd1d6c6d-daf0-5320-87b8-bb4d93d3dd0d` |
