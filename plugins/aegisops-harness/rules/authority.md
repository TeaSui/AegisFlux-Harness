# Authority

- **Only the user approves a spec or a plan, merges, releases or deploys.**
  - Why — Self-approval defeats the gate.
  - How — Wait for the user's standalone `/aegisops-harness:approve <slug>` or `/aegisops-harness:approve <slug> --plan`, even for delegated work. Leave the PR open until they request a merge.

- **Never bypass a hook or gate, forge approval or add a CI waiver.**
  - Why — The next stage relies on that evidence.
  - How — Fix the finding. If the gate is wrong, report it and stop.
