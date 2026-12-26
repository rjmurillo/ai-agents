# Chesterton's Fence Investigation: Planning Artifacts Gate

Measured on 2026-12-25 at `76500ebbd6`.

## What Exists

- **Structure**: one validator with two checks. The first compares hour estimates
  in an epic or PRD with the task breakdown. The second finds specialist
  conditions (`QA: ...`, `Security: ...`) that no table row mentions.
- **Location**: `build/scripts/validate_planning_artifacts.py` (403 lines) and
  its test file (449 lines).
- **Scope**: four callers. The `planning-advisory` pre-commit job, the
  `planning-artifacts` pre-push job, the `Planning Artifacts` pre-PR gate, and
  `.github/workflows/validate-planning-artifacts.yml`.

## Historical Context

- **When created**: 2025-12-16, commit `48978cea06`, PR #49, issue #44. It was
  `Validate-PlanningArtifacts.ps1` then. Commit `7b8347daad` (2026-02-10) ported
  it to Python.
- **Original purpose**: CodeRabbit reviewed PR #43 and found two real gaps. An
  epic said 8 to 14 hours and its task breakdown said 12 to 16. QA conditions in
  a PRD did not reach the work breakdown.
- **Original design**: PR #49 changed both sides together. Agent prompts told the
  planner and task generator to write an `Estimate Reconciliation` section and a
  `Conditions` column. The validator checked that they did.
- **Historical evidence**: `git show 48978cea06`, files
  `phase1-handoff-remediation-pr43.md` (P1-2, P1-3, P1-4) and
  `phase2-complete-handoff.md`.

## Current Function Analysis

- **Intended function**: catch an agent that did not follow the prompt format.
- **Emergent functions**: none found.
- **Writers of the checked format, all gone**:
  - `4aa87f2fe3` (2026-04-12) removed the orphan-condition text from the agent
    templates. `d6f01867f8` (2026-06-27) removed the last copy, in
    `.github/agents/`.
  - `b01fcad550` (2026-12-01) removed `milestone-planner` and `task-decomposer`.
  - The `plan` skill writes to `.project-toolkit/plans/active/`. The `spec` skill
    writes to `.project-toolkit/specs/`. The validator read neither folder.
- **Writers that remain**: the architect, devops, implementer, qa, and security
  agents can still save `impact-analysis-*` or `implementation-notes-*` files in
  the folder. Their templates ask for no condition bullets. They do ask for an
  effort estimate, but the estimate check runs only when a `task*` file exists,
  and no template or skill names one there.
- **Stale docs that still name such files**, for example:
  `docs/ideation-workflow.md` (the `spec` row), `docs/agents/implementer.md`,
  `.agents/AGENT-INSTRUCTIONS.md`, `.agents/governance/naming-conventions.md`,
  and the report template in `.agents/governance/consistency-protocol.md`. The
  skill sources do not follow them, so they are not evidence of a writer.
- **Failure modes prevented**: none measured. See the replay below.

## Investigation Findings

### Replay over history

The current checks ran against the planning folder at each of the 80 commits on
`main` that touched it. Method: import the validator from
`76500ebbd6` (2026-12-25), list the commits with `git log origin/main -- .agents/planning .project-toolkit/planning`,
read the top-level `*.md` files at each commit, pick the file the validator picks,
and call `find_orphan_conditions` and `check_estimate_consistency`. The version
count is wider: it covers every distinct `*.md` content under the folder,
subfolders included. The top level alone holds 138 of the 174, also with 0 orphans.
A reviewer repeated the commit, version, and orphan counts on 2026-12-25.

| Question | Result |
|---|---|
| Commits where the condition check fails | 0 of 80 |
| Distinct Markdown versions in the folder with an orphan condition | 0 of 174 |
| Commits where the estimate check reports a gap | 4 of 80 |

The 4 estimate reports are false. They compare
`PRD-visual-studio-install-support.md` with `tasks-agent-consolidation.md`, two
unrelated features. No caller passed `--fail-on-warning`, so an estimate gap
could not fail a run.

The replay used the current rules on old trees. It does not show what an author
fixed before a commit.

### The validator reads one file

With no `--feature-name`, the condition check reads only the first `plan*` file,
or the first `task*` file, or the first file in sort order. No caller passed
`--feature-name`. On 2026-12-25 it read `INDEX.md` and none of the other 6 files.
A probe put an orphan condition in `feature-x.md` next to `INDEX.md`, and the
gate reported PASS. The same condition in a single `PLAN-a.md` made it fail, so
the check itself works.

### Two records said "keep"

- `docs/WORKFLOW-VALIDATION.md` said "Keep both". That audit asked if the local
  and CI runs duplicate each other. It did not ask if the check finds anything.
- `.agents/governance/FAIL-OPEN-INVENTORY.md` said "keep advisory". That audit
  asked if the job may swallow an exit code. It did not ask that question either.

### Earlier removal of the sibling

`scripts/validation/consistency.py` was removed in `03569ca578` (2026-07-28).
`.agents/governance/consistency-protocol.md` gives the reason: the planning
folder stopped carrying PRD and task pairs. The same reason applies here.

## Decision

- [x] **REMOVE**: the original problem had two halves, a writer and a checker.
  No agent or skill writes the format now, so the checker has nothing to check.

**Rejected: MODIFY.** A fix that reads every file still finds 0 orphan
conditions in 174 versions. A move to `plans/` and `specs/` also finds 0 in 219
files (every `*.md` in both folders at `76500ebbd6`, 2026-12-25), because those documents do
not use this format.

**Rejected: KEEP as advisory.** An advisory run still costs a hook job, a CI
workflow, and upkeep, and it has no measured catch.

**Rejected: restore the writers.** The conditions text left the templates in a
prompt change, and the two planning agents left later. The replay also covers the
months when those writers were active, and it found no orphan condition there. So the
history shows no catch that would justify a new writer.

## Risks And Rollback

- **Lost**: a future author who adds a `QA:` bullet to the first plan file gets
  no failure. Nothing else traces conditions to tasks. This risk is accepted.
- **Not affected**: `.project-toolkit/planning/` stays a valid spec location for
  `ai-spec-validation.yml` and the PR template.
- **Not required for merge**: no job in the deleted workflow is in
  `REQUIRED_CONTEXTS` (`scripts/ci/ruleset_required_contexts.py`).
- **Rollback**: `git revert` the squash merge commit. No data or format changes.
- **Restore when**: an agent or skill again writes estimate and condition tables
  to a tracked folder. Point the validator at that folder and check every file.
