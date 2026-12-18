# SPEC: Consistent plugin instructions

## Goal
Make the plugin easier to read and extend by giving each kind of instruction a predictable form and checking it in CI.

## Context
Claude Code and Codex share authored instructions. The [contributor guide](../../../CONTRIBUTING.md#authoring-formats) links the three design references and explains how the conventions apply here.

## Constraints
Keep existing command names, stage transitions, report formats and approval boundaries. Keep knowledge on demand and shared rules within the existing size budget.

### Security
Assets include protected actions and approval intent. A misleading generated command could request the wrong permission.
- SEC-1: Preserve explicit invocation for approval and user-started documentation workflows.
- SEC-2: Validate hook declarations without executing hook code. Preserve existing gate decisions.

## Acceptance Criteria
- [x] FMT-1: Reject missing, empty, duplicated or reordered sections in both skill trees, the reviewer and knowledge articles. Ignore headings in examples. Test: test_fmt_1_sections
- [x] FMT-2: Require actionable rules, structured hook documentation and public command argument hints. Test: test_fmt_2_contracts
- [x] FMT-3: Reject unscoped tool hooks and missing timeouts on either host. Test: test_fmt_3_hooks
- [x] FMT-4: Generated instructions use Codex paths and explicit approvals. Rule sync preserves project content outside one managed section and rejects ambiguous markers. Test: test_fmt_4_projection
- [x] FMT-5: Both documentation commands and approval require explicit invocation in Codex. Test: test_fmt_5_invocation

## Non-Goals
Adding autonomous triggers, changing the lifecycle or introducing a second source of skill instructions.
