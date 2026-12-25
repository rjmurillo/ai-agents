# aspire.dev dropped its agentic workflows, and gh-aw cannot run unattended here

## Question

Can GitHub Agentic Workflows (gh-aw) take over this repository's maintenance chores: queue health reports, stale PR branch updates, label upkeep, and cache cleanup?

## Conventional answer

Issue #8343 (2026-12-22) cites microsoft/aspire.dev as proof: it "runs gh-aw in production", with a maintenance workflow for cleanup, reports, and branch updates.

## First-principles position

The mechanical part of these chores is deterministic, so a model adds cost and failure modes there and no value. Judgment work, such as release necessity in the queue review, still needs an agent. This repository gates every CI job that calls a model behind a reviewer, so that agent cannot run unattended on gh-aw.

## Evidence with limits

- aspire.dev had no agentic workflow source or lock file on 2026-12-24. It deleted three on 2026-07-02 and replaced the last with a script on 2026-07-21 (its PR 1351: "Every step the agent performed was already deterministic"). The generated gh-aw maintenance workflow, which calls no model, still runs there.
- Its four gh-aw workflows succeeded in 37 of 180 runs. One had 39 runs in a row with no success, 2026-05-21 to 2026-07-10, from mixed causes. Its PR 1342 blames an expired token, and 5 of the 39 runs hit a 20-minute cap.
- gh-aw's tokenless Copilot path needs an organization-owned repository (v1.4.8 docs, read 2026-12-24). This one is user-owned. ADR-114 puts every job that calls a model behind a required reviewer, with a stored credential or without.
- gh-aw's model-free branch update pushes with `GITHUB_TOKEN`, so CI on each updated PR waits for approval (GitHub Docs, read 2026-12-24).
- Existing cost: `python -m scripts.friction_judge queue` prints the health line with 0 tokens in about 9 s (3 runs, 2026-12-24). The T3 thread around it used 793,928 prompt tokens in one run (2026-12-18).
- Limits: no gh-aw agent job ran here, so its token cost on this chore is not measured. The aspire.dev script also failed in 50 of 146 runs (2026-12-24).

## Decision

Drop gh-aw for all four chore classes. Check that a cited adopter still runs the tool before you copy it. Full numbers: `.project-toolkit/analysis/gh-aw-maintenance-chores-evaluation-2026-12-24.md`.
