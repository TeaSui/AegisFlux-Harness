# Contributing to AegisOps-Harness

Maintainer guide for editing this plugin's instruction artifacts. It is not loaded into agent sessions.

## Authoring formats

Use the smallest component that owns the behavior. The formats below are repository conventions. [Claude Code best practices](https://code.claude.com/docs/en/best-practices) separates reusable procedures from automatic checks. [Building always-on agents](https://claude.com/resources/articles/building-always-on-agents) informs the treatment of permissions, durable state and handoff. [The AI-native SDLC playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook) connects those checks to review and verification.

| Component | Write it here | What the reader needs |
|---|---|---|
| Skill | [skills/execute/SKILL.md](plugins/aegisops-harness/skills/execute/SKILL.md) | Trigger, inputs, procedure, stop conditions and evidence |
| Slash command | [skills/generate-service-docs/SKILL.md](plugins/aegisops-harness/skills/generate-service-docs/SKILL.md) | The same skill format, plus argument syntax and invocation policy |
| Hook | [hooks/security-gate.py](plugins/aegisops-harness/hooks/security-gate.py) | Event, input, allow or block decision, errors and blind spots |
| Rule | [rules/evidence.md](plugins/aegisops-harness/rules/evidence.md) | A short action, rationale and concrete application |
| Subagent | [agents/code-reviewer.md](plugins/aegisops-harness/agents/code-reviewer.md) | Tool boundary, independent task and exact return format |
| Knowledge base | [references/tdd-edge-cases.md](plugins/aegisops-harness/references/tdd-edge-cases.md) | When to consult it, the authoritative guidance and how to check the result |

### Skills and slash commands

Create `skills/<name>/SKILL.md` in the plugin. The directory name is the command name. Keep the description to one line with a distinctive trigger. Write each public command’s argument hint as a nonblank, quoted string on one line. Use this outline, with one title and the four sections in order. Put optional details under `###` headings. Keep parseable examples in fenced blocks under `### Format` in Output.

```markdown
---
name: <name>
description: "<When to use it and what it produces>"
argument-hint: "<required> [optional]"
---

# <Task>

## Inputs

Identify the arguments, their defaults, required state and sources to read.

## Steps

1. Resolve the target and check prerequisites.
2. Perform the work and run the check that proves it.

## Stop conditions

Name blockers, the decision owner and how to resume.

## Output

Name the artifacts, evidence, unresolved risks and next action.
```

- A public skill becomes `/aegisops-harness:<name>` in Claude Code or Qoder CLI and `$<name>` in Codex. Use `disable-model-invocation: true` for user-started commands. For an internal helper, use `user-invocable: false` and omit the argument hint. Keep the existing approval hooks in control of sign-off.
- Edit canonical skills only. Register the skill in `tools/map.py`. The map reads argument hints from frontmatter. The generator discovers canonical skill directories and owns host-specific paths, prompts and invocation policy. Review any stale generated files it flags after a rename or policy change. Check all three hosts after changing a shared instruction.

### Subagents and references

A subagent uses the workflow outline with `## Permissions` before Inputs. Set `name`, `description`, `tools`, `model` and `effort` in frontmatter. List only necessary tools. Define what the reviewer can read or change, how missing evidence affects its verdict and the exact report the caller accepts.

A knowledge article starts with one title, followed by `## Use when`, `## Guidance` and `## Verification`. Name the decision that needs the article, keep the detailed procedure or schema here and end with a concrete check. Link the article from its consumer as described under [Reachability](#reachability).

### Rules and hooks

Rules are loaded every session. Use a title and a blank line between lessons. Keep the action, Why and How on separate lines.

```markdown
# <Scope>

- **<Action>.**
  - Why — <Failure or risk this prevents>.
  - How — <Concrete action or safe alternative>.
```

For hooks, put the following fields in the Python module docstring. Register each entry point in the host's hook manifest with its event, applicable matcher, plugin-relative command and timeout. Shared helpers describe their callers. Test allowed, denied and malformed inputs. Keep expensive suite runs in verification.

```python
"""Event: <Host event or calling gate>.
Inputs: <Fields and durable state read>.
Decision: <Allowed and blocked cases, exit codes and side effects>.
Failure: <Behavior when input or a dependency is unavailable>.
Limits: <Unobserved actions and the independent control that covers them>.
"""
```

### Host adapters

Keep the engine in `scripts/aidlc_lib/` and edit the shared Markdown under `plugins/aegisops-harness/`. Claude Code reads that directory directly. A named `<!-- host:name -->` block contains the default text and ends with `<!-- /host -->`. For a new block, register the skill and name in [the renderer](plugins/aegisops-harness/scripts/adapters/__init__.py) and test both outputs. Missing, duplicate or unexpected blocks fail generation. Keep lifecycle steps that apply to every host outside the blocks.

- [Codex](CODEX.md) reads generated `codex/skills/`. The local marketplace omits portable `plugin.json` so Codex selects its native manifest. Preserve the Claude entry points used by the bundled [DeepSeek launcher](DEEPSEEK.md).
- [Qoder](QODER.md) uses the same installation paths as Claude with different metadata, hooks and approval syntax. [The packager](tools/package_host.py) renders those files in an isolated directory. Keep Qoder-specific hook registration in `adapters/qoder/`. The core engine files must match byte for byte.
- Both packaging commands use committed files. Run packaged tests after committing. Use a fresh destination for every build.

### Verify a change

Run from the repository root. Review the generated diff before committing. Test one normal invocation and one stop condition in each affected host when available.

```sh
python3 plugins/aegisops-harness/scripts/build_codex_skills.py
python3 tools/map.py
python3 tools/check-setup.py
python3 plugins/aegisops-harness/scripts/build_codex_skills.py --check
python3 evals/descriptions/run.py
python3 evals/runtimes/run.py
python3 -m unittest discover -s tests
```


## Single Source of Truth (No Harmful Duplication)

**Scope:** Authoring or editing any instruction / reference artifact — skills, `docs/`, rule files, READMEs, ADRs, agent definitions. Governs when you may restate content that already lives in another file.

## The litmus test (primary criterion)

Before copying or restating content from another file, ask:

> **"If the source file changes, must I edit this copy to keep it correct?"**
> - **Yes → harmful duplication.** Do not copy. Point to the source instead.
> - **No → acceptable.** A pointer, cross-reference, or illustrative naming is fine.

This test **outranks the "it's just a curated subset" justification.** A curated subset of a rule/doc body still fails the test — when the source changes, the subset goes stale. "Curated subset" is not a license to duplicate; the sync-burden test is the deciding line. Decide with the litmus test first; reach for "curated subset" only to describe content that already passes it.

## Acceptable inline

- **Pointers / cross-references:** "`X` applies — see `path/to/source`." Editing the source never breaks the pointer.
- **Illustrative naming with no completeness contract:** list a few item *names* followed by "…and the rest", explicitly delegating authority to the source (and any enforcing tool). No "this is the full list" promise → no sync burden.
- **Domain specialization that ADDS value:** instantiate an abstract rule for the local context (e.g. name which decisions are the high-risk ambiguity points here, or which concrete source types to cite). This carries information the source does not.

## Harmful (do not do)

- Verbatim or near-verbatim copies of a rule/doc body in a second file.
- Restating a checklist a **tool already enforces** (e.g. duplicating lint rules a linter checks). Point to the tool; do not hand-maintain a parallel list that silently drifts from it.
- "Standalone for portability" copies of content that is itself always loaded/available in the relevant context — that pays a real maintenance cost for a portability benefit you don't need. Drop the copy; keep the pointer.

## When a duplicate is genuinely unavoidable

Rare. If you must restate, add a provenance marker so drift is detectable: `synced from <source> as of <SHA>`.

## Reachability

`references/` is never auto-loaded. Every file in them must be named from a skill or command, an agent, or a hook message (as `${CLAUDE_PLUGIN_ROOT}/…` in agents, commands and `SKILL.md`; plugin-root-relative inside `references/`). Prefer one hop; a `rules/` stub that only points to a reference is a smell. `python3 tools/check-setup.py` verifies that every `aegisops-harness:<name>` and bundled path resolves.

## This repository runs its own lifecycle

A change to the engine, a hook, a stage skill or the evals goes through the plugin itself, loaded from the checkout (`claude --plugin-dir plugins/aegisops-harness`): `/aegisops-harness:aidlc <request>`, with the spec in `docs/specs/<slug>/`. `.aidlc.json` pins the verify command (`tests/junit_runner.py`, which writes the JUnit report the gates read), and CI runs `aidlc ci` on every pull request (`lifecycle gate`).

- **Tests name the criterion they prove** (`test_rfd_1_…`): the gate needs a passing test per acceptance criterion in the pinned run. A gap found by a proof, an eval run or a review becomes a failing test first.
- **A new gate says what it cannot stop.** A check that reads files the session can write is a guard rail; write that in its docstring and keep the README's trust model (Enforce it in CI) true.
- **The config format is schema 1** (`.aidlc.json`): add optional fields; anything that changes what an existing file means is a new schema and a major version.
