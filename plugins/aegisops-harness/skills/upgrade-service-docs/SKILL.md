---
name: upgrade-service-docs
description: After a merge, promote verified behavior into existing documentation and trace each criterion to its test and revision. Start only on user request.
argument-hint: "[service-name] [feature-slug or short description]"
disable-model-invocation: true
---

# Upgrade service docs

## Inputs

Promote a merged change into the living docs and record it on its spec: step 6 of `learn`. Source code is the only source of truth for living docs; specs are inputs, not facts.

- **Change:** `$ARGUMENTS`. If it is missing, infer it from the current branch or the specs at `integrated` in `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/aidlc.py" status`. Ask only if several remain.
- **Layout:** read `${CLAUDE_PLUGIN_ROOT}/references/documentation-layout.md` first. It owns the trees (§2, §3), the spec folder (§4) and root resolution (§6.1).
- **This command owns** the living files and the lifecycle fields of the spec's `README.md`. It never edits the spec's `spec.md`, `plan.md`, `tasks.md`, `review.md`, `integrate.md`, `learn.md` or ADRs.

## Steps

1. **Resolve** the service root, the system root and the spec folder. With no spec (`/aegisops-harness:fix`), skip steps 2, 3 and 7 and compare the code changes with the living docs directly.
2. **Confirm the merge.** The spec is at `integrated` and its commits are on the target branch (merge or squash). Run promotion on that branch, never in an implementation worktree.
   - Spec at an earlier stage: finish that stage first (`/aegisops-harness:integrate`).
   - Change not merged: stop with `NEEDS_CONTEXT`.
   - A spec with no `key:` (written before AIDLC): the merge is enough, and steps 3 and 7 are done by hand.
3. **Trace.** Write `## Traceability` in the spec README by hand.
   - For each criterion, record its ID, matching tasks from `Covers:`, the test from `Test:` and the result (`pass`, `fail`, `manual`, `none` or `not run`).
   - On the merged checkout, obtain results from `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/aidlc.py" verify <spec>`.
   - Compare the changed classes, endpoints, events, tables and config with the table and contract changes. Leave failing or pending criteria pending.
4. **Service docs**, in place, in this order:
   - `api-contracts.md`: link the contract source; never re-type schemas.
   - `events.md`, `business-logic.md`.
   - `architecture.md`: change Code conventions or Test strategy only if a pattern, framework, runner command or test layout changed.
   - `data-model.md`.
   - `security.md`: add the implemented rules from the spec's `### Security` to the register as `<feature>/<control id>` (`SEC-1`) with a link to the spec; retire the rules of any superseded spec.
   - `configuration.md`.
   - `troubleshooting.md`: in Known concerns, add what the change introduced or left pending (from `DONE_WITH_CONCERNS`) and remove what it resolved.
   - `README.md`: the specs index and the ADR index.
   - `AGENTS.md` (layout §2.1), last: refresh `## Read first` for living files added or renamed, `## Open work` (add a spec while it is open; drop the one you are promoting, which `learn` step 7 marks `learned` right after), and `## Commands` only if the build or test command changed; the 80-line limit holds. Never touch `## Notes`.
   - The index limit excludes the managed rules and team notes. Preserve both verbatim.
<!-- host:update-index -->
   - If `CLAUDE.md` lacks `@AGENTS.md`, add that one line and say so.
<!-- /host -->
5. **System docs.** When a system root exists, update in order.
   - Catalogs in `03-cross-cutting/` — `all-apis-catalog.md`, `all-events-catalog.md`, `all-topics-and-queues.md`.
   - Flows in `02-collaboration/` — `end-to-end-flows.md`, `sequence-diagrams.md`, `integration-points.md`.
   - Service entry at `01-services/<service>.md`.
   - Update `00-overview/service-map.md` only for boundary changes. Refresh the root `AGENTS.md` service list and map link for added or renamed services.
6. **Style.** Use Mermaid for diagrams. Describe current behavior only; link open specs instead of narrating intent.
7. **Record the promotion.**
   - Set README `source_revision` to `<repo>@<sha>` for every affected repo, using a commit that contains the change, and `docs_promoted: <today>`.
   - The stage is moved by `aidlc advance <f> learned`: never hand-edit `status:`.
   - If the change supersedes a spec, set the old spec's `superseded_by`.
   - Never rewrite the spec's intent to match what merged.
8. **ADRs.**
   - Make sure `adr/` exists: create it with a `.gitkeep`, and at the system root too for a cross-service ADR.
   - Confirm that every ADR the spec links exists. Report a missing one as a gap; never write it.
   - Refresh the README ADR index (number, title, status). Record implementation status only in the index, never in the ADR.
   - List decisions you notice in the code that have no ADR as candidate ADRs.

## Stop conditions

If the merge is unconfirmed, follow step 2. Protect existing content throughout the update.

- Update in place. Before creating a missing living file, check `git check-ignore -q <path>` and `git worktree list`: if the file is ignored or exists in another checkout, stop and report instead of creating a divergent copy.
- No duplicates or parallel trees. Never move or delete `specs/`, `adr/`, `plans/` or the legacy role folders.

## Output

1. What changed in the code.
2. The docs updated or created (`AGENTS.md` included), with full paths and a one-line note each.
3. The traceability table and the source revisions.
4. The ADR check: `adr/` present, ADRs linked, missing ADRs, candidate ADRs.
5. Gaps that need human review.
