# SPEC: Shared host adapters and hook verification for PR #34

## Goal
Run one AIDLC lifecycle from Claude Code, Codex CLI and Qoder CLI. Make PR #34 accountable for the behavior of the installed adapters through a dedicated spec and the protected lifecycle check.

## Context
The adapter branch already contains the shared engine and twelve skills. It incorporates the provider and instruction work from #41 and adapts the standalone Qoder implementation from #42. Their approvals belong to those changes. This spec covers the combined installation and enforcement boundaries on #34.

## Constraints
Preserve main v10.2 configuration discovery, verification tiers and the existing Claude installation. Keep the CLI and project evidence interoperable. DeepSeek remains an optional model provider for Claude Code and Codex CLI.

### Security
Assets include team instructions, pinned configuration, approved documents, local trust decisions and provider keys. A missing handler, unintended approval or linked path could change protected files.
- SEC-1: Use temporary homes and disposable Git repositories for probes. Never change the user's hook trust, read private credentials or send repository content to a model provider.
- SEC-2: Require explicit, single-use Codex and Qoder approval for the right session, worktree, Git identity and document. Reject mismatches, intervening prompts, expiry and concurrent replay.
- SEC-3: Exercise the installed hook commands and check their effects. A rejected edit must leave the protected file intact. Record missing runtime or trust evidence explicitly.
- SEC-4: Keep branch protection, independent review, required stages and the pinned test command intact.

## Acceptance Criteria
- [ ] HST-1: All three host layouts expose the same skill set and engine, preserve team files and block stage advancement before approval. Test: test_hst_1_host_contract
- [ ] HST-2: Registered edit hooks deny protected configuration and approved text changes and allow an ordinary edit. Codex also checks patch moves. Test: test_hst_2_registered_edits
- [ ] HST-3: Codex and Qoder prompt and tool hooks consume one matching approval and reject mismatched, changed or replayed attempts. Test: test_hst_3_approval
- [ ] HST-4: The CI command selects the branch-bound spec, rejects an unverified stage and reads its passing tests from a fresh run. Test: test_hst_4_lifecycle
- [ ] HST-5: Record CLI versions, hook discovery, observed decisions, isolation and any gaps per host. Distinguish events emitted by a CLI from replayed fixtures. (Verify: check — inspect runtime-checks.md and the native probe results)

## Non-Goals
Adding telemetry, authenticating external model accounts, changing global settings, approving on someone's behalf, merging or releasing the plugin.
