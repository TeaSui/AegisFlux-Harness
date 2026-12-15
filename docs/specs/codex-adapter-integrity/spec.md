# SPEC: Preserve Codex adapter policy and reviewer integrity

## Goal
Address the remaining adapter findings from the first tracing review in the same stacked PR, preserving the shared lifecycle contract.

## Context
- The [adapter](../../../CODEX.md) translates native patch events, manages a section of AGENTS.md and uses [the reviewer contract](../../../plugins/aegisops-harness/agents/code-reviewer.md). The first tracing review identified gaps in all three areas and in generated paths. [Approval binding](../codex-approval-binding/spec.md) has a separate scope.
- Assumption: Codex supplies structured tool input and the local checkout. A local guard cannot replace protected branch checks.

## Constraints
Preserve the Claude path, existing review requirements, two-round cap, human approvals and protected CI. Keep stdlib and Python 3.9 compatibility. No new external service or credential.

### Security
- SEC-1. Protect approved text against patch moves or mixed edits. Allow only the established acceptance checkbox exception for an unambiguous edit.
- SEC-2. Protect reviewer output and operator data. A subprocess failure cannot reveal stderr. Incomplete or contradictory evidence cannot establish approval.
- SEC-3. Preserve operator-owned instructions outside managed boundaries.

## Acceptance Criteria
- [ ] CAI-1: Check both sides of file moves and each patch target. Allow a pure checkbox edit of a protected spec. Deny mixed text edits, ambiguous patches and protected plan edits. Test: test_cai_1_patch
- [ ] CAI-2: Reviewer rejects ambiguous, nonterminal or incomplete reports and suppresses failure stderr. Require one evidenced checklist for the requested mode. Test: test_cai_2_review
- [ ] CAI-3: Explicit spec-free fix mode reviews a bug and regression test. Normal review and readiness still require a spec. Test: test_cai_3_fix
- [ ] CAI-4: Preserve bytes outside the managed section on init and sync. Optional discovery of an unreadable or invalid AGENTS.md leaves initialization successful. Test: test_cai_4_rules
- [ ] CAI-5: Generated Codex skills use valid rules paths, avoid self-import instructions and document the explicit fix review mode. Test: test_cai_5_generation

## Non-Goals
- Changing the reviewer verdict, rerunning exhausted reviews, changing GitHub policy, editing installed hooks or authorizing any automatic approvals (added).
