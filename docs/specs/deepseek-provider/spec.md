# SPEC: DeepSeek provider

## Goal
Run the existing AIDLC workflow with DeepSeek from Claude Code and Codex, including independent review.

## Context
- DeepSeek documents [Claude Code](https://api-docs.deepseek.com/quick_start/agent_integrations/claude_code/) and [Codex](https://api-docs.deepseek.com/quick_start/agent_integrations/codex/) as clients.
- Assumption: users want to choose a provider per session and keep the host's skill and approval conventions (source: the request to support DeepSeek alongside Codex).

## Constraints
Preserve the shared engine, host hooks, approvals, review isolation and pinned suite. The ordinary launch path must still work with existing settings.

### Security
Assets include provider credentials, repository content and review output. Risks include unintended disclosure to another provider and copying a token to disk, arguments or diagnostics.
- SEC-1: Require explicit selection and a nonblank environment key before launching DeepSeek. Use only the documented provider endpoints.
- SEC-2: Keep credentials out of launcher arguments and saved settings. Discard reviewer process diagnostics that could echo them.
- SEC-3: Fail a misconfigured DeepSeek review without retrying against another provider.

## Acceptance Criteria
- [ ] DSK-1: Claude Code loads the plugin with DeepSeek for the writer and reviewer, without forwarding conflicting Anthropic credentials. Test: test_dsk_1_claude
- [ ] DSK-2: Codex uses Responses with model metadata for patch tools, preserving the project and host settings across separate launches. Test: test_dsk_2_codex
- [ ] DSK-3: Review uses the selected model and read-only sandbox for readiness, code and spec-free fixes. Each mode requires its own checklist, evidence, findings and consistent final verdict. A normal review retains its default provider even with a key present. Test: test_dsk_3_review
- [ ] DSK-4: Invalid selection, absent credentials and process failures are observable without printing secrets or falling back. Test: test_dsk_4_errors

## Non-Goals
A separate workflow engine, new approval semantics, a provider proxy, global client reconfiguration and unattended installation.
