# SPEC: Native runtime observations

## Goal
Measure actual Claude Code and Codex agent work, tool latency, token use and cost without allowing observability to influence any action.

## Context
- Codex 0.177.1 selected portable skills instead of the compatibility skill path when both manifests were present. A separately packaged compatibility installation discovered the generated skills and three hooks. [Package contract](https://developers.openai.com/plugins/build/plugins) and [hooks](https://developers.openai.com/codex/hooks/).
- The [Codex event stream](https://developers.openai.com/codex/noninteractive/) provides turn and item transitions plus final token counts. [Claude Code streaming](https://code.claude.com/docs/en/headless) and [usage accounting](https://code.claude.com/docs/en/agent-sdk/cost-tracking) provide tool starts and results, cumulative token categories, duration and estimated USD cost.
- The operator requested runtime cost first, then an explicit rate card, otherwise no cost. A runtime estimate is never an invoice.
- Assumption: an explicitly invoked observer of a fresh single-turn CLI stream is sufficient for usage measurement (added). Interactive sessions need no transcript access. Desktop installation and hook execution are verified independently.

## Constraints
Preserve both existing packages, the shared engine, Python 3.9 compatibility, caller output, return codes and the [tracing contract](../otel-harness-tracing/spec.md). Use only built-in libraries. Add a reproducible Codex installation that resolves the native adapter, retaining normal hook review. Do not modify policy.

### Security
Protect prompts, code, tools, user identities, local secrets and approval integrity from hostile event streams.
- SEC-1. Require both telemetry opt-in and deliberate invocation. Never log or store events or export arguments, model names, paths, transcript content, raw IDs or error text.
- SEC-2. Allow only known events, tool categories, numeric counters, outcomes and locally measured times. Bound records, correlation state and output. Ignore invalid data without affecting the runtime.
- SEC-3. Never authorize tools or change trust. Preserve upstream sampling. Prevent cross-run correlation by default.

## Acceptance Criteria
- [ ] NAT-1: An installable Codex distribution resolves only the generated skills and expected adapter hooks while preserving the portable and Claude packages. Test: test_nat_1_distribution
- [ ] NAT-2: Fresh Claude Code and Codex events produce linked agent and tool spans with observed durations and outcomes. Missing or unmatched events cannot manufacture successes. Test: test_nat_2_events
- [ ] NAT-3: Count final usage once, including cache reads and writes where known. Reasoning tokens are a subset of output. Reject inconsistent, negative, boolean and non-finite values. Test: test_nat_3_usage
- [ ] NAT-4: Distinguish runtime USD estimates from operator rates per million tokens. Charge each category once. Omit unknown costs, including incomplete rates, and preserve actual zero. Test: test_nat_4_cost
- [ ] NAT-5: Disabled, unsampled, malformed, oversized and concurrent sessions preserve isolation. No sensitive fields reach a receiver, file or diagnostic. Removing opt-in stops the next export. Test: test_nat_5_privacy
- [ ] NAT-6: Exercise each trusted plugin separately. Match real usage, a tool operation and the observed agent duration to a decoded trace. Record versions and sanitized results (Verify: manual — real native runs require operator trust and valid model credentials)

## Non-Goals
- Interactive transcript mining, inferred list prices, changing access controls or issuing approvals (added).
