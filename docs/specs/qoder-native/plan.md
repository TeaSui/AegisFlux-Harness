# PLAN: Native Qoder CLI plugin

## Approach
Package a single skill tree with a native manifest. Let Qoder load project memory and project rules. Supply absolute paths at session start and bind a short-lived approval intent to an explicit user prompt. Use the existing lifecycle commands, hooks and CI policy.

## Trade-offs
A literal slash command is observable in the prompt event. If a client omits it, the user must approve in their own terminal. Local plugin data cannot independently authenticate a person. Protected-branch checks remain necessary. A temporary installation verifies discovery without requiring a model account.

## Files Affected
The repository marketplace, plugin metadata, skills, agent, references, rules, hooks, rule installation, setup checker, documentation, tests and CLI eval.

## Sequencing
Validate the installation path first, then replay prompt and tool events. Check project rule preservation and finish with native CLI discovery.
