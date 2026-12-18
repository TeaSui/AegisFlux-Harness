# PLAN: Verify the combined plugin on PR #34

## Approach
Audit the existing adapters on the Codex feature branch. Add deterministic regression tests for the installed layouts, registered handlers and branch-aware CI. Use synthetic projects and local model responses for native hook checks where supported. Capture the actual decision and protected file contents, separating CLI evidence from direct handler replay. Fix confirmed integration defects with narrow regression tests.

## Trade-offs
Pinned CI runs the reproducible offline tests on Python 3.9 and 3.12. Optional CLI probes depend on the installed version and its trust or login requirements. Keep those results and gaps in a separate evidence file. A passing replay alone cannot establish native dispatch. A draft bound to an existing PR must stay blocked until its required stages pass.

## Files Affected
docs/specs/shared-host-adapters/, tests/test_shared_host_adapters.py, evals/runtimes/, and any host registration or hook code with a reproduced defect. Keep the base verification configuration and the earlier feature records untouched.

## Sequencing
First capture the baseline and check the installations. Exercise edits and prompt approval through the packaged hooks. Test branch selection and a negative lifecycle result. Run the pinned suite and obtain an independent review before advancing to verified. Check GitHub at the pushed SHA. To roll back an adapter, restore the last reviewed package and review its hooks again.
