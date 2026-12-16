# slim-code: what was removed and what stays

Base: `origin/main` at 10.2.0, 4606 lines of Python under `plugins/` and `tools/` (3613 code, about 990 docstring, comment and blank lines).
After: 4604 lines. **-2 lines (-0.04%).** The goal of one half is not reachable without changing behavior; this report says why.

## Removed, one class per commit

| Class | Lines | Proof |
|---|---|---|
| Unused imports (`import os` in `tools/check-setup.py`, `import json` in `tools/map.py`) | -2 | AST walk: no use of either name in code (the text hits are inside prose strings); `py_compile`, `check-setup.py`, `map.py --check`, golden recording and the full suite (370 tests) unchanged |
| Unused loop variable (`index` of `enumerate` in `model.py` `code_changes`) | 0 | AST: assigned, never read; the yielded entries and their order are identical; full suite unchanged |

Each commit was run with the full suite (370 tests: the 365 of the base plus the 5 golden tests) and the golden recording; both were green at both commits.

## Why nothing more is removed (the candidates that stay)

| Candidate | Size | Why it stays |
|---|---|---|
| Docstrings, comments, blank lines | about 990 | Documentation, not code (Non-Goals). Every gate states in its docstring what it cannot stop, and the rules point at them. Removing them is safe for behavior but needs the user's yes and a new spec |
| `from aidlc_lib.x import *` layering (27 lines) | 27 | Names resolve through the import order; `aidlc.py` re-exports everything to the hooks and to every test through `aidlc.<name>`. Untangling changes how names resolve, for a gain of under 30 lines |
| Unreferenced functions and classes | 0 | The scan finds none: every function and class is referenced outside its own definition (CLI dispatch, hooks, other modules) |
| Duplicated code | 0 | No two functions have the same body (AST), and the only repeated 5-line blocks are the `import *` lines above |
| `host` in `pr.py` `Bitbucket.__init__` | 0 | Assigned and never read; renaming it saves no line |
| Presets (`STACKS`), hook boilerplate, config parsers | - | Public surface: a subcommand, a flag, a hook, a config field or an exit code would change (Constraints) |
| `commands.py` (810), `parsers.py` (566), `integrate-gate.py` (401), `pr.py` (394) | - | The largest files; each function is live, each gate branch is a case a test or the golden recording covers; removing one weakens a check (SEC-3) |

## What it would take to go further
- One half of the lines is only reachable by removing documentation (about 21%) and then features (subcommands, hooks, stack presets, the PR tool), which breaks the constraint that no public behavior goes.
- A separate spec could trim the docstrings, or drop named features with the user's decision on which.

## What was added
`tests/test_slim_golden.py` and `tests/golden/slim/*.json`: a recording of the base's CLI, hook and gate behavior, its public surface and its test names, replayed on every run. They add lines under `tests/`, which is outside the count.

## How the scans were run (to repeat them)
Run from the repository root on the base or on this branch; each prints what it finds and nothing else.

```python
import ast, pathlib, re, collections
files = [p for r in ('plugins', 'tools') for p in pathlib.Path(r).rglob('*.py') if '__pycache__' not in p.parts]
src = {p: p.read_text() for p in files}
for p in files:                                   # 1. functions and classes with no reference outside their own definition
    for n in ast.walk(ast.parse(src[p])):
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and not n.name.startswith('__'):
            pat = re.compile(r'\b' + re.escape(n.name) + r'\b')
            if sum(len(pat.findall(s)) for s in src.values()) - 1 == 0: print('unreferenced', p, n.name)
bodies = collections.defaultdict(list)            # 2. functions with the same body (docstring ignored)
for p in files:
    for f in ast.walk(ast.parse(src[p])):
        if isinstance(f, ast.FunctionDef):
            body = [b for b in f.body if not (isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant))]
            if len(body) >= 2: bodies[ast.dump(ast.Module(body=body, type_ignores=[]), annotate_fields=False)].append((str(p), f.name))
print([v for v in bodies.values() if len(v) > 1])
```
3. Unused imports and never-read locals: per file, the names bound by `import` or assigned in a function that no `ast.Name` load reads. Found: `os`, `json`, `index`, and `host` in `pr.py` (renamed, no line saved).
4. Repeated blocks: every 5-line window of stripped lines (four of five longer than 12 characters) that appears twice; the only hits are the `from aidlc_lib.x import *` lines.
