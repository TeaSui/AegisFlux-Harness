# SPEC: Native Qoder CLI plugin

## Goal
Install and run the six-stage AegisOps workflow in Qoder CLI using a single native plugin, independently of the provider branch.

## Context
- Assumption: Qoder CLI is the target host because the request is a conversion of a terminal plugin. The repository's default branch is `main`.
- Qoder documents [plugin discovery](https://docs.qoder.com/cli/plugins), [memory](https://docs.qoder.com/cli/memory) and [hook events](https://docs.qoder.com/cli/hooks-reference).

## Constraints
Keep the existing project spec format, CI checks, pinned suite, mutation tier and approval boundaries. An install must work from outside the plugin checkout. Removing the plugin must leave project documents in place.

### Security
Project files and approval records are protected assets. An impersonated user, stale prompt or cross-project replay could authorize the wrong transition.
- SEC-1: Only a standalone approval command from the user grants the agent one attempt, for the exact slug and document, in the same session and worktree with the same Git approver.
- SEC-2: Refuse invalid or expired approval attempts, including concurrent replay. Keep independent protected-branch review in place.
- SEC-3: Preserve team notes and existing rules. Keep configuration and approved-spec checks on file tools, and the secret and integration checks on shell commands.

## Acceptance Criteria
- [x] QDR-1: A session started in another checkout receives the installed engine path even when it contains spaces. Test: test_qdr_1_session
- [x] QDR-2: An approval requires a matching prompt, succeeds once and refuses replay. Test: test_qdr_2_approval
- [x] QDR-3: Registered file hooks refuse edits to approved documents and existing verification configuration while allowing ordinary source writes. Test: test_qdr_3_protected
- [x] QDR-4: Rule installation and sync preserve project memory and team conventions while refreshing the versioned rules. Test: test_qdr_4_project
- [x] QDR-5: Qoder CLI discovers the skills and reviewer from the local marketplace and the installed engine runs in a temporary project. (Verify: check — python3 evals/qoder_cli.py)

## Non-Goals
Changing provider configuration, publishing a release, modifying global settings during tests or certifying other Qoder clients.
