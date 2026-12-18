## Learn
- Spec: FMT-1 through FMT-5 cover both host projections. Literal examples in project notes demonstrated why a single pair of matching strings cannot establish ownership.
- Plan: The shared source and generator keep host policy in one place. Saving the round-one SHA also makes the scope of the follow-up review explicit.
- Checks: Combined error strings masked absent Claude diagnostics when the Codex path ended in the same text. Checking diagnostics by full path caught a separate mutation for each Claude check.
- Rules: Keep quoted command hints in CONTRIBUTING.md and keep project-owned examples in the sync regression suite. No team rule or ADR was added.
- Next: Use spec `adapter-main-parity` to reconcile generated commands with the newer engine after the Codex base is updated. This plugin uses CONTRIBUTING.md and the generated command map in place of service docs.
