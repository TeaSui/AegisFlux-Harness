# PLAN: DeepSeek provider

## Approach
Start either interactive CLI with process-local settings. Resolve the plugin from the launcher so a session can work in a different repository. Package Codex without the portable manifest so the CLI selects its generated skills. Pass the review model to the separate Codex process and reuse the same provider options. Exercise both boundaries with stand-in executables and synthetic credentials.

## Trade-offs
A bundled Codex catalog supplies patch metadata without installing a global provider profile. Recheck the catalog with the real CLI after model changes. Keeping the key in the environment requires trusting child tools and the target project. Exiting the session restores the usual launch path.

## Files Affected
tools/package-codex.py, the plugin's scripts/deepseek.py, codex/deepseek-models.json and scripts/codex-review.py, tests/test_deepseek.py, evals/runtimes/deepseek_cli.py and installation guides.

## Sequencing
Implement the session launcher and catalog first, then route the isolated reviewer and verify error handling. Use the readiness reference before implementation and the agent's Steps through Output for code changes. Validate the mode's report before printing it.
