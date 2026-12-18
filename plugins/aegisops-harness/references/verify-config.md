# The pinned verify command: `.aidlc.json`

## Use when

Consult when pinning a suite, mapping evidence to test layers or diagnosing a missing JUnit result.

## Guidance

- `aidlc config init` with no flags reads the build: Gradle's `Test` tasks (`test`, `cucumber`, `integrationTest`, ...) all go in, names matching integration/perf/load/e2e/mutation to the slow tier, the rest to the fast one, one layer per task. A lint, mutation or secrets tool the build lacks is installed, then the full suite runs it: `gitleaks` with `brew install`, and the spotless (ratcheted from the default branch, google-java-format) and pitest Gradle plugins added to `build.gradle` at their newest release, falling back to an older one when `./gradlew testClasses` fails with it (the edit is put back when none works). What could not be installed stops `config init`: it writes nothing and prints the reason (fix it, run it again). `--no-install` skips the install and waives those tools with a reason. Other stacks start from their preset. It never overwrites, and a `.aidlc.json` that exists is changed only by a person (`hooks/config-guard.py` blocks the agent; a Gradle test task the file does not run is a WARN on every load).

```json
{ "schema": 1, "verify": { "tiers": {
    "fast": { "cmd": "npm run test:ci", "junit": "reports/*.xml" },
    "slow": { "cmd": "npm run test:perf && npx stryker run", "junit": "reports/slow/*.xml" } },
  "layers": { "unit": "\\.unit\\.", "perf": { "pattern": "\\.perf\\.", "tier": "slow" } },
  "guardrails": { "lint": "eslint", "secrets": "gitleaks", "mutation": "stryker" } } }
```

### Test tiers and reports

- `verify.tiers.fast` is the first pinned command: the cheap, stable tests (lint, unit, integration, Cucumber, ...), run once. Each task's `Test:` narrows it for red and green. It is required.
- `verify.tiers.slow` is optional: the costly tests (performance, benchmark, load, mutation on a wide scope). `verify` runs the fast tier first and the slow one only when the fast tier came out green (exit 0, no failed test); a failure there stops it and says `slow tier not run`. The two reports are merged for the criteria. The slow `junit` may be `"none — <reason>"` for a tool that judges by its exit code (mutation testing writes no JUnit report): the waiver shows in the verify report and the `inception ci` claims, and a layer cannot live in a tier whose JUnit is waived. Mutation testing belongs in this tier and runs only at `verify`, never in `execute`.
- `junit` (in a tier) is the glob of JUnit reports. The runner must write one: Gradle and Maven do; Go `gotestsum --junitfile`; Rust `cargo nextest` with a junit profile; PHP `phpunit --log-junit`; Node `vitest --reporter=junit` or `jest-junit`; pytest `--junitxml`. Or `"none — <reason>"`: criteria are then traced by a text search, with a warning. Keep reports git-ignored. `"ci": "none — <reason>"` for a repository without CI.

### Evidence by layer

- `verify.layers` (optional) names the kinds of test and how to recognise one: `{"unit": "test-results/test/", "feature": "cucumber"}`, each a regex matched against the test's report path and class name. A criterion names the layers that prove it, `(Verify: test unit+feature)`, and `verify` needs a passing test of each, found by the story ID; none named, any passing test proves it. A JUnit waiver cannot prove a layer. `specify` proposes the layers from the build file and the feature folders; the person merges them with the rest of the file.
  - A layer is a regex, or `{"pattern": "<regex>", "tier": "fast" | "slow"}` (default `fast`): `"layers": {"unit": "test-results/test/", "perf": {"pattern": "\\.perf\\.", "tier": "slow"}}`. A layer in the `slow` tier needs `verify.tiers.slow`, and its tests are expected in that command's reports; a criterion `(Verify: test unit+perf)` is proven by a passing test of each layer across both tiers.
  - Java with JUnit and Cucumber: logic is `unit`, behavior a user sees is `unit+feature`, and the fast tier's `junit` also matches the Cucumber report.

### Guardrails

- `verify.guardrails` is the book's Layer 1 made explicit: `lint` (linter, type check), `secrets` (scanner) and `mutation` (mutation testing on the touched files). Each is the name of a tool that appears in a tier's `cmd`, or `"none — <reason>"` (the reason shows in the verify report and the `aidlc ci` claims). One not declared warns; a named tool the command does not run fails. The check matches whole words of the command (comments and `splint` for `lint` do not count) but proves only that the command names the tool, not that it runs (`true || gitleaks` matches): the reviewer reads the command. What the command does not cover, the reviewer carries. The `security-gate` hook already scans every commit with gitleaks; name it here when the command also scans in CI.

## Verification

- The file is read from the default branch (`origin/<default>`): a branch cannot change the command that verifies it. A file only on the branch is onboarding: used, with a warning a person must read.
- `aidlc config init --stack java|node|go|rust|php|python` writes a preset into the fast tier (command, JUnit glob, the three guardrails, what to install); or `--cmd "<full lint, types, tests and secrets command>" --junit "<glob>" --lint <tool> --secrets <tool> --mutation <tool>`, each a tool the command really runs or `"none — <reason>"`.
- Run `aidlc verify <slug>` and inspect the tier exits, test counts and evidence for each criterion.
