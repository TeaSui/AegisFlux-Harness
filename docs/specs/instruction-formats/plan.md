# PLAN: Consistent plugin instructions

## Approach
Use workflow sections for skills and reviewers, a shorter lesson for always-loaded rules, a reference outline for on-demand guidance and a module docstring for hook contracts. Validate both host projections and derive the command map from the skill metadata.

## Trade-offs
Keep host syntax in the generator. A strict top-level outline makes navigation predictable while subordinate headings and fenced examples allow task-specific detail. Use static checks for structure and the existing behavioral tests for gate decisions.

## Files Affected
Plugin skills, agents, rules, references, hooks, Codex outputs and generator, project rule templates, setup checker, command map, contributor documentation and tests.

## Sequencing
Define the formats and structural checks, validate hook registrations, then regenerate both host instructions and verify invocation policies.
