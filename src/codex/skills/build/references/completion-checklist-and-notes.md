# Build checklist, rationale, and script notes

Read this before you declare a build done, or when you need the purpose of
`validation_trigger.py`.
Section and phase names refer to this skill's `SKILL.md`.

## Verification

- [ ] Complexity tier assigned, and the oversight level matches the tier table
- [ ] Pre-mortem run, with its top risks recorded in the plan or handoff
- [ ] Every test traces to a named AC identifier
- [ ] Every test was seen failing on the right assertion before its code existed
- [ ] Any guard or detector added in this build was run against the branch and observed firing
- [ ] All four exit gates returned clean, or each failing gate is reported FAILED with its "Gate failure disposition"
- [ ] Commits are atomic, with test and implementation committed together
- [ ] Phase 2b trigger ran before any Phase 3 edit; on activation, the decision record passed `validation_record.py` before editing a validation target

## Rationale for Phase 3 steps

- Step 2: Serena is not in every harness (fresh installs without MCP, copilot-cli runtime).
- Step 3: The test expresses the AC contract; code exists only to make it pass. Tests written after code confirm the code's behavior, not the spec's contract.

## Reference files this skill does not use

- [Design qualities and error handling](implementer-design-and-errors.md), [code impact analysis](implementer-impact-analysis.md), and [estimation](implementer-estimation.md) serve the `implementer` agent. This skill's slice workflow does not use them.

## Scripts

| Script | Purpose | Exit codes |
|--------|---------|------------|
| `validation_trigger.py` (this skill's script directory) | Decides whether Phase 2b composes `evidence-provenance` (file ownership) and the `test` skill's `references/validation-authority.md`, from planned or verified changed paths and diff effects. Emits the decision, matched targets, and the skip or activation reason as JSON. | `0` decision emitted, `2` config error (no changed paths, or an unknown effect name) |
