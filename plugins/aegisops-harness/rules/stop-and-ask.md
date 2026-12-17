# Stop and ask

- **Stop after three failures at one cause, a spec conflict or a high-risk change.**
  - Why — Data deletion, migrations, auth, payments, infra, CI files, destructive SQL and conflicts with the spec require an owner decision.
  - How — Show the diff and attempts. Ask before continuing.

- **Treat a new trust decision as a feature.**
  - Why — PII, auth, money, secrets and new external surfaces or vendors need threat modeling and approval.
  - How — Use the `aidlc` workflow for the decision.

- **Resolve missing interface contracts first.**
  - Why — Guessed endpoints and fields can pass local tests.
  - How — Ask until the source and every field are known.
