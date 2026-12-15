# Independent telemetry security review

An independent read-only agent reviewed `82b32c8` and rechecked the fixes at `5042ae6` on 2026-12-15. Its security verdict on that revision was **PASS with one availability warning**. This covers the seven findings below. The reviewer reported 37 selected offline tests passing and a clean diff check. The review excluded live provider behavior, native execution and packaging. It predates the session correlation merge and later evaluation fixes. It does not supply human GitHub approval.

| Finding | Resolution at 5042ae6 |
| --- | --- |
| A LangSmith name could refer to a different project | Resolve one project by exact name, then check its UUID against the supplied ID and stored run. |
| A Langfuse key could export to an unintended project | Check the authenticated project before sending. Reject ambiguous results. |
| A stalled provider could exhaust both senders | Separate semaphore budgets by destination. |
| A short response could contain parseable JSON | Require bounded bodies with consistent HTTP framing. |
| Provider diagnostics could disclose an invalid timestamp | Replace response values with fixed errors and suppress diagnostic tracebacks. |
| Ambiguous numeric URL hosts could resolve unexpectedly | Reject ambiguous authorities before sending. |
| Unrelated tool completion events could close a span | Require a matching item type and inspect the operation result. |

The reviewer also simulated an unavailable project preventing startup of the other route. Both selected projects must validate before the listener starts, so no unverified route can receive traffic. Operators can start one destination separately. See [routing instructions](../telemetry.md#route-a-dedicated-collector) and `test_tpr_2_project_preflight_fails_closed` in [the transport tests](../../tests/test_telemetry_providers.py). The [routing decision](../specs/telemetry-providers/adr.md) explains the limits of this isolation.
