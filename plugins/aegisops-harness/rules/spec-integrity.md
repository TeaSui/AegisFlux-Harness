# Spec integrity

- **Reopen approved text before changing it.**
  - Why — Approval covers the exact spec or plan.
  - How — Ask, run `aidlc advance <f> proposed --back --reason "..."` (`specified` for plans), edit and reapprove. At `integrated`, Learn amendments use `aidlc approve` again.

- **Identify additions to the request.**
  - Why — A reviewer needs to distinguish your choices from the owner's words.
  - How — Mark them `Assumption:` or `(added)`.

- **Leave test acceptance boxes to the engine.**
  - Why — They record proof.
  - How — Run `advance ... verified`. Tick only confirmed `Verify: check|manual` items and task checks proven by tests.
