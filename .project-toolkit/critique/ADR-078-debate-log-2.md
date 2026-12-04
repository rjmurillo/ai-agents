# ADR-078 debate log 2: retire the orchestrator agent

## Scope

Reduced-panel `adr-review` debate (architect, critic) on the Amendment 2026-12-04 to `.project-toolkit/architecture/ADR-078-autoplan-orchestrator-router-boundary.md`, and on the status change of `.project-toolkit/architecture/ADR-065-orchestrator-as-router.md` to `rejected`. The panel is reduced because the change is prose and metadata only: no executable enforcement changes. Prior debate log: `.project-toolkit/critique/ADR-078-debate-log.md` (closed). Claims ledger: `.project-toolkit/critique/ADR-078-amendment-2026-12-04-claims-ledger.md`. Base: `origin/main` 49eef33d6 (2026-12-04).

## Round 1

| Agent | Vote | Findings |
|---|---|---|
| architect | BLOCK | P0: eight `orchestrator.shared.md` sections (Orchestration Budget, Reliability Principles, Output Bounds, Context Budget Management, Failure Path, Constraints, Tools, When to Produce vs When to Route) had no owner. P1: session-start read item missing; live ADR-065 gates not in removal scope; no Status pointer in ADR-078. P2: lifecycle baseline, README rows, `decision-makers`. |
| critic | DISAGREE-AND-COMMIT | P1: count 14 vs 13 after the retrospective agent leaves; "no longer exists" overclaim; effective date ambiguous; survey figures unverifiable; retrospective claim unbacked. P2: ADR-065 Date line, skills-not-drivers, symlinks. |

## Resolution

All findings were applied: a duty-table row for the eight sections, a row for the remaining three (Reference Loading, Reasoning Protocol, Core Behavior), the Session Start row naming both checklist items, an Effective date item that lists the gates and rule citing ADR-065 and the symlinks, a Status pointer, counts of 13 surviving bodies, survey figures labelled owner-reported, ledger rows 15 to 18, `decision-makers: [rjmurillo]`, the README index regenerated, and the ADR-065 entry removed from `adr_lifecycle_baseline.json` (the baseline only shrinks).

## Round 2

| Agent | Vote | Remaining |
|---|---|---|
| architect | DISAGREE-AND-COMMIT | P1: three sections unowned; `## Date` stale. P2: banner tense. All fixed after the vote. |
| critic | DISAGREE-AND-COMMIT | P2: two lines still said 14; two non-binding ADR-065 citations unlisted. All fixed after the vote. |

## Consensus

2 of 2 agents DISAGREE-AND-COMMIT, no BLOCK, no open P0 or P1. Dissent recorded: ADR-065 is `rejected` while four gates and one rule still cite it until the removal change merges. The ADR discloses this in Decision item 7. Neither agent ran `pre_pr.py`.

## What this log does not establish

Ledger rows 5 to 8 (probe commits) were run by the author, not re-run by a reviewer. The usage figures in ledger row 13 come from an owner survey outside the repository.

## Round 3: /review axes on head 36bf04df3

The `/review` Stage-2 axes (analyst, architect, qa, security, devops, roadmap, reliability, observability, agent-safety, decision-rigor, code-quality) and the correctness pass ran on that head. All returned PASS except decision-rigor, which returned WARN. Applied after the review: the D3 and D4 labels now match the owner decisions; the Context scopes the usage survey to the owner and records the retrospective retirement as owner preference; the Failure Path duty has a named owner; alternative H (deprecate first) is recorded; reversibility and the receipt cost are stated; the ADR-065 banner now says the rejection takes effect when the amendment merges. Not applied: a survey export in the repository (the survey is a local owner file) and a dated revisit trigger (a date is an owner decision).

## Round 4: review thread on the removal scope

A PR review thread on the Implementation section said the removal scope omitted `AGENTS.md`. Verified: `AGENTS.md` lines 15, 20, 24, and 27 name the orchestrator. The Implementation section now lists those four lines in the removal scope. `AGENTS.md` itself is not edited in this PR.
