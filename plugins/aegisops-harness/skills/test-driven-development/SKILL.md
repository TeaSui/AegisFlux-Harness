---
name: test-driven-development
description: "Red-green-refactor before any production code: run the new test, see it fail for the expected reason, then make it pass. Invoked by build and fix."
user-invocable: false
---

# Test-Driven Development

**Hard rule:** red, green, refactor. Before any production edit, run the new test in this session and show it failing for the expected reason: it fails, not errors; the behavior is missing, not a typo. A written but unrun test is not evidence. If tests cannot run in this repository, say so and name the check that stands in.

No hook enforces this (a hook cannot tell a change that needs a test from docs, config or a refactor under coverage). `verify` does: the pinned suite needs a passing test per criterion, and the `mutation` guardrail catches tests that stay green without the change. Mutation testing runs only there, in the slow tier; never run it, or flip the code by hand to fake a red, inside this loop.

## Evidence per change

| Change | Evidence |
|---|---|
| New behavior, bug fix | red, green, refactor; a regression test seen failing before the fix and passing after |
| Refactor | regression coverage of the behavior first, green throughout; a behavior missing on the way gets a failing test first |
| Prose, formatting, generated output, config | the check that detects the real defect (parse, schema or reference check, lint, build, command fixture); config that changes runtime behavior also gets a behavior check when practical. No test that restates the implementation |

Untested code you change gets tests for the behavior you touch. A check that cannot run is named as a gap with the best evidence used instead; never report a skipped check as passed.

## Seams

Test at seams: the public interface where behavior is observed. Use the seams the spec or plan names (no spec: the highest existing seam, else the fewest new ones, ideally one; say which in one line). Never test internals or private methods; verify through the interface, not a side channel such as querying the database. Expected values come from the story or a worked example, never recomputed the way the code does. One vertical slice at a time: one test, one implementation, repeat; never all tests first. With a spec, name each test with its story ID (`RFD-3`) and use the glossary's terms.

## Cycle

Three runs per change: red and green on the new test only (the task's `Test:` command, narrowed to it), then the full suite once at `verify`. Never the full suite in this loop.

1. **Red:** one test, one behavior, named for it, real code (mocks only when unavoidable), assertions from the criterion, never copied from the implementation.
2. **Verify red:** it passes at once → the behavior exists or the test misses it; fix the test, never force an unrelated failure. It errors → fix the error until it fails correctly. A failure you cannot explain is not a valid red.
3. **Green:** the simplest code that passes; no unrequested options, no unrelated refactor.
4. **Verify green:** this test and the others pass, output clean. A failure means fix the code, not the test.
5. **Refactor** on green only, adding no behavior. Then the next failing test.

Cannot see how to test it: write the wished-for API and the assertion first. Ask the user only when the expected behavior is theirs to decide, listing the approaches tried.

## Edge cases

Implementation already written before the test, or mocks that outweigh the test: `${CLAUDE_PLUGIN_ROOT}/references/tdd-edge-cases.md`. In short: write the test from the requirement and show it failing against the pre-change behavior; assert real behavior, never that a mock was called.

## Done when

- Every new or changed behavior has a test seen failing for the right reason, then passing; edge cases and error paths are covered.
- Applicable checks pass; skipped ones are named; new failures and warnings are investigated and pre-existing ones told apart.
