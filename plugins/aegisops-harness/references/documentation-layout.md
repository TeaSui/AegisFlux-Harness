# Documentation layout

## Use when

Use this layout to locate project docs and identify who writes each file. Resolve paths from the owning scope root (§6.1). Examples use Claude Code command names. In Codex, replace `/aegisops-harness:<name>` with `$<name>` and follow the host's approval rules.

## Guidance

### 1. Separate by lifecycle

- Living reference, rewritten to match verified code: `docs/*.md`, fixed set (§2, §3).
- Change spec, edited while active, frozen once learned and promoted: `docs/specs/<feature>/`.
- Decision record, immutable (superseded, never rewritten): `docs/adr/NNNN-<decision>.md`.
- Workflow state, disposable: `plan.md`, `tasks.md`, `docs/plans/`.

No role-based trees (`docs/requirements/`, `docs/security/`, `docs/contracts/`, `docs/design/`, `docs/domain/`) for new work; projects that have them keep them (§6.2, §8).

### 2. Service scope — `<service>/docs/`

Living files are written only by `/aegisops-harness:generate-service-docs` (build/normalize) and `/aegisops-harness:upgrade-service-docs` (promote); workflow agents read them.

```
<service>/AGENTS.md      # the index a session reads first (§2.1); CLAUDE.md imports it with `@AGENTS.md`
<service>/docs/
├── README.md            # purpose, ownership, reading order, index of specs/ and adr/
├── architecture.md      # C4 container/component, deployment, NFR/SLO, conventions, test strategy
├── business-logic.md    # domain flows, real class/method names
├── api-contracts.md     # summary + error codes; links the contract source (§6.4)
├── data-model.md        # entities, fields, relationships, invariants
├── events.md            # name, payload, producer, consumer
├── security.md          # posture + active security-rule register (§5 step 5)
├── configuration.md     # config keys, flags, env vars
├── troubleshooting.md   # failure modes, dashboards, playbook, tech debt
├── diagrams/            # Mermaid sources
├── adr/                 # owner: integrating session (`learn`, step 5); only hard-to-reverse decisions
├── specs/<feature>/     # change specs (§4); never touched by normalization
└── plans/               # optional; never touched by normalization
```

Living files describe only what the code does now (intent and gaps go in specs). A single repo with no system root uses this layout at the repo root.

#### 2.1 `AGENTS.md`: what a new session reads first
Claude Code imports the index through `@AGENTS.md` in `CLAUDE.md`. Codex loads `AGENTS.md` directly. Keep the index to 80 lines of pointers so a session can load each document on demand. The limit applies only to the index. Preserve team instructions and the entire managed Codex rules section, including both marker lines.

```markdown
# <service>
<One sentence: what the service does, from the code.>

## Commands
- Test: <command narrowed to a test>; full pinned verify: `.aidlc.json` (`verify.tiers.fast`).
- Build / run: <command from the build file>.

## Read first
- docs/README.md: index and reading order.
- docs/architecture.md: structure, code conventions, test strategy.
- docs/business-logic.md: the domain flows. (only files that exist)
- docs/adr/NNNN-<slug>.md: for each guarded area, a line such as `internal/auth/: do not refactor without reading ADR-0007`.

## Open work
- docs/specs/<slug>/: <status> (every spec not yet `learned`)

## Rules
- Point to the active rules, either .claude/rules/ for Claude Code or the managed section for Codex.

## Notes
<The team's own lines. Never touched by the skills.>
```

The documentation skills update only the service summary and the four index sections above `## Notes`. Keep all other content intact. A system root gets the same shape, listing its services and `00-overview/service-map.md`.

### 3. System scope — `<system-root>/docs/` (multi-service)

Same owners as §2.

```
<system-root>/docs/
├── README.md
├── 00-overview/         system-overview.md (C4 context, style, principles), service-map.md
├── 01-services/         README.md, <service-name>.md (role + contract summary; links into <service>/docs/)
├── 02-collaboration/    end-to-end-flows.md, sequence-diagrams.md, integration-points.md
├── 03-cross-cutting/    all-apis-catalog.md, all-events-catalog.md, all-topics-and-queues.md, shared-concepts.md
├── 04-ai-friendly/      how-to-add-new-service.md, how-to-safely-modify-a-flow.md, key-files-and-entrypoints.md, common-debugging-playbooks.md
├── adr/                 # never touched by normalization
├── specs/<feature>/     # cross-service changes; never touched by normalization
└── plans/               # optional; never touched by normalization
```

### 4. Change spec — `docs/specs/<feature>/`

`<feature>`: stable kebab-case slug for **one change** (`auth-login`, later `auth-login-mfa`); no numbers, dates or `-v2`. Reuse the folder only while active; afterwards a new slug links back. Create with `aidlc init`.

The integrating (main) session writes every file. `aidlc advance` edits README `status`/`updated`/`branch`; a task in `tasks.md` is done when every one of its done checks is ticked. Formats: the `specify`, `plan`, `verify`, `integrate` and `learn` skills.

| File | Content | When |
|---|---|---|
| `README.md` | frontmatter, one-line index, `## Traceability` (written by the promote step) | every spec |
| `spec.md` | Goal, Context, Constraints (incl. `### Security`), Acceptance Criteria (criterion n = `<KEY>-n`), Non-Goals | every spec; a pasted one is saved verbatim |
| `plan.md` / `tasks.md` | approach, trade-offs, files, sequencing / atomic tasks with a done check each (skill `plan`) | every spec |
| `review.md` / `integrate.md` / `learn.md` | checklist and findings / GO-NO-GO, version, checks, rollback, post-release verification / the five Learn answers (skills `verify`, `integrate`, `learn`) | before `verified` / `integrated` / `learned` |

README frontmatter is the only lifecycle metadata in the folder:

```yaml
---
status: proposed        # a stage; set only by `aidlc advance`
key: RFD                # 2-6 capital letters, unique per repository; acceptance criterion n is RFD-n
branch: feat/<slug>     # written by `aidlc advance executing`
security: required      # or: not-applicable — <reason> (no trust boundary)
scope: <service> | system
affects: [<service-or-module>, ...]
approved_by: <name> (<date>)        # written by `aidlc approve`: a person's approval, or `<name> (delegated in request)`
plan_approved_by: <name> (<date>)   # written by `aidlc approve --plan`
source_revision: [<repo>@<sha>, ...] # set on promotion; one per affected repo
docs_promoted: YYYY-MM-DD           # set by upgrade-service-docs once the living docs were updated
superseded_by: <slug>                # set on the old spec when a new one replaces it; its status stays learned
breaking: approved                  # optional: breaking change explicitly approved
updated: YYYY-MM-DD
---
```

### 5. Lifecycle

Only `aidlc advance` changes `status:`; never edit it by hand.
1. **Propose.** `aidlc init`; the main session writes the spec.
2. **Accept.** Only explicit user/team approval of the spec text, recorded by `aidlc approve` (an edit afterwards needs a new one); the plan has its own (`--plan`). Implementers use `specified`+ specs (`proposed` only if the dispatch says so).
3. **Decide.** A decision that outlives the change → draft `adr.md` in the spec folder; `learn` writes the ADR after the merge, linked from the spec. A smaller build-time decision → the commit message of its task.
4. **Implement.** Implementers apply the accepted interface change to the authoritative contract source (§6.4). They never rewrite spec files; contradictions found in code → `DONE_WITH_CONCERNS`.
5. **Promote.** After merge, `/aegisops-harness:upgrade-service-docs <service> <feature>` folds verified behaviour into living files, appends active security rules to the living register as `<feature>/SEC-1`, writes `## Traceability`, sets `source_revision` (must contain the change: `git merge-base --is-ancestor`) and `docs_promoted`. The spec is at `integrated` until `aidlc advance <f> learned`. Never rewrite intent to match what merged. Not merged yet → keep status, report it.
6. **Supersede.** New slug; old README gets `superseded_by`; its rules are retired in the register.

### 6. Resolution rules

1. **Owning scope.** Service root for single-service work; system root = nearest ancestor with `docs/00-overview/`, else with ≥ 2 service roots. Only authorized scopes. Unversioned system root over separate repos → say so (cross-service specs cannot ride a branch).
2. **Reuse beats default.** Write to an existing equivalent location (`docs/security/`, `docs/decisions/`, `openapi/`, module READMEs, …) and return that path. Never migrate, rename or duplicate docs unless asked.
3. **One writer per file** (§2–§4); everyone else reads and cites.
4. **Authoritative contract source.** Contract-first: the schema folder the build consumes (`api/`, `openapi/`, `proto/`). Code-first (springdoc, NestJS, FastAPI): the code, with `api-contracts.md` linking the generated spec. Prose links, never re-types, schemas.
5. **Domain terms and ADRs.** No glossary file: domain terms live in `business-logic.md` and `data-model.md` (cross-service: `03-cross-cutting/shared-concepts.md`), in the code's own names. ADRs in `docs/adr/NNNN-<slug>.md`, only for hard-to-reverse, surprising, real trade-offs. Entities: per service in `data-model.md`.
6. **`/aegisops-harness:fix`** creates no spec folder; if it changes documented behaviour, update the living file in the same change.
7. **Docs are tracked.** If `git check-ignore -q docs/specs/x.md` succeeds (often a personal `core.excludesFile`), add `!/docs/` and `!/docs/**` to the repo `.gitignore`. `tools/check-setup.py` (a development tool, not shipped) warns about this.

### 7. Staleness

Applies to living files and active specs. A promoted spec (`docs_promoted` set) and a spec with `superseded_by` are history, never refreshed; read living files for current behaviour.

### 8. Legacy path mapping

`docs/requirements/<f>.md` → `specs/<f>/spec.md`; `docs/security/{threat-model,rules,stride}-*.md` → the spec's `### Security` + living register; `docs/contracts/*.yaml` → `specs/<f>/contracts/` (proposed) or the authoritative source (implemented); ADRs under `docs/contracts/` → `docs/adr/`; `docs/design/<f>.md` → `specs/<f>/plan.md` (approach, trade-offs); `docs/domain/*` → `data-model.md`, `shared-concepts.md`; a one-change `docs/plans/YYYY-MM-DD-*.md` → `specs/<f>/tasks.md`; contracts in module READMEs → `api-contracts.md` + authoritative source (README keeps a pointer).

## Verification

Resolve each link from its owning root. Check for duplicate living files, broken spec or ADR links and missing index entries. Leave unknown files for the owner.
