# SPEC: Bind Codex approvals to one repository and approver

## Goal
Protect explicit approvals from reuse, redirection and false confirmation. Preserve existing human approval, secret, spec and integration gates.

## Context
- The operator requested a separate spec for the first two findings in the native review of PR #35. The hooks came from its base PR #34.
- [Codex hook contract](https://developers.openai.com/codex/hooks/) supplies the event name, session, working directory, prompt and tool input. The [Codex adapter](../../../CODEX.md) accepts a plain `$approve <slug>` command, optionally followed by `--plan`, for one use within five minutes.
- The [engine](../../../plugins/aegisops-harness/scripts/aidlc_lib/commands.py) uses the target repository's Git user.name for the approval label. This local label cannot attest a GitHub identity.
- Assumption: the operator trusts the local Git configuration, plugin installation and private plugin storage. A person can still run the CLI directly for exceptional targets or labels (added).

## Constraints
Maintain Python 3.9 support. Do not change the manual CLI, the Claude approval contract, release controls, branch protections, test policy, plugin trust or telemetry defaults. Reject unsafe automated calls with a bounded diagnostic. An unavailable hook requires direct action by a human.

### Security
Protect the integrity of approval records against missing event data, wrong targets, replay, competing requests and inherited process state.

- SEC-1. Require a valid prompt and a positive, single-use match for each Codex approval. Neither successful execution of an unrelated hook nor an environment flag grants approval.
- SEC-2. Match the original worktree, local approver, session, slug and spec or plan selection. Refuse overrides, ambiguous commands and delegated calls in the Codex automation path.
- SEC-3. Expire stale records and reject malformed or missing data. Report no private inputs. At most one concurrent caller may consume a given intent.

## Acceptance Criteria
- [ ] CAB-1: Exact spec and plan approvals work once. Missing or malformed events and inherited verification flags cannot authorize a write. Test: test_cab_1_events
- [ ] CAB-2: Reject a different worktree, approver, slug or approval type, target or identity overrides and compound approval commands. Test: test_cab_2_binding
- [ ] CAB-3: Expired, corrupt, superseded and concurrently consumed intents fail safely. Diagnostics omit user input. Test: test_cab_3_consumption
- [ ] CAB-4: Preserve non-approval commands and the other gates. Document direct operator recovery and hook review after upgrades. Test: test_cab_4_compatibility

## Non-Goals
- Cryptographic identity, automatic review approval, accepting formatted chat text as a command or changing the user's installed hooks (added).
