# PLAN: slim-code

## Approach
Record first, delete second, prove each deletion. Before any line goes, a golden recording is taken from the unmodified base: the CLI output of a fixed set of invocations, the hook decisions for fixed payloads, the gate verdicts on fixtures, and the list of the public surface. The tests that replay it (`tests/test_slim_golden.py`) pass on the base, so a later red means a deletion changed behavior. Then candidates are found by analysis (no production reference, an exact duplicate, an unused import) and removed one class per commit, each with its proof in the commit message. The report ends with what stays and why.

What the analysis already shows on the base (4606 lines under `plugins/` and `tools/`, of which 3613 are code and about 990 docstrings, comments and blank lines):
- No function or class is unreferenced outside its own definition.
- Two unused imports (`tools/check-setup.py`, `tools/map.py`).
- About 17 lines sit in duplicated 5-line blocks (`commands.py`, `aidlc.py`, `api.py`).
- The `import *` layering of `aidlc_lib` is shared by every module and re-exported to tests through `aidlc.py`.

So the reduction this spec can safely reach is small (low single digits of a percent), nowhere near one half. The plan does not stretch the proof to reach a number (SLM-7).

## Trade-offs
- **Remove whole features or files to reach one half**: rejected here; it breaks the constraint that no subcommand, flag, hook or config field goes. It is the only route to a large cut, and it is the user's call (a different spec).
- **Strip docstrings and comments (about 990 lines, 21%)**: changes no behavior and is the only large safe number, but it is documentation, not code, and the project's rules lean on those docstrings (each gate states what it cannot stop). Not in this spec; needs the user's yes.
- **Untangle the `import *` layering**: risky (names resolve by module order, tests import through `aidlc`), small gain. Rejected.
- **Merge hook boilerplate across `spec-guard.py` and `config-guard.py`**: gain of a few lines, but `hooks.json` and the hooks' fail-open behavior are public and security-relevant (SEC-3). Rejected.
- **Golden recording over writing new unit tests**: the unit suite stays; the recording is the cheap way to pin the surface that no unit test pins.

## Files Affected
- tests/test_slim_golden.py (new), tests/golden/slim/ (new recordings)
- tools/check-setup.py, tools/map.py (unused imports)
- plugins/aegisops-harness/scripts/aidlc_lib/commands.py, api.py, plugins/aegisops-harness/scripts/aidlc.py (only where a duplicate is proven)
- docs/specs/slim-code/ (spec, plan, tasks, review, integrate)
- CHANGELOG.md and plugin.json (a patch version, only if the user asks to publish)

## Sequencing
T1 records and replays the base (green before any deletion). T2 removes the proven candidates, one class per commit, with the suite and the golden green after each. T3 writes the report of what remains and why.
