# Skill ROI, catalog collapse reconciliation, and gstack comparison

Status: WIP handoff to the coordinator thread, 2026-11-29. Derived numbers only. No raw prompts or responses from the hub log.

## 1. Skill invocation ROI (hub log, ClickHouse `hub.requests`)

Method: Skill `tool_use` blocks parsed from the last 256 KiB of each response, per day. 2026-11-26 excluded as an anomaly (1,916 calls, about 13,002 sessions, INFERRED to be the #7779 routing eval).

- Baseline: 546 calls to the 104 project-toolkit skills. 63 of 104 skills had 0 calls.
- Top: review 134, ship 79, push-pr 62, pr-comment-responder 55, autoplan 41, skill-doctor 34, adr-review 25, github 18, security-scan 17, adr-generator 15.
- Demand is PR workflow (review, ship, push-pr, pr-comment-responder), not coding (build, test, analyze near 0).

## 2. Reconciled fold plan (functional, logical, operational)

- Functional decides the form (skill, reference, script). Logical decides the owning job (J1 to J10 in `hermes-pack-jobs-to-be-done-2026-11-25.md`). Operational decides the fit (host listing budget).
- Folds (18 skills, about 2,650 tokens, 14.0% of always-on skill tokens): spec-generator to spec; pr-quality, security-detection, taste-lints, golden-principles to review; pr-review to pr-comment-responder; pr-autofix to pr-babysit; memory-consolidate, memory-enhancement, curating-memories, memory-documentary to memory; analysis-provenance to evidence-provenance; cynefin-classifier to autoplan; style-enforcement, validation-authority to test; world-model-diagnostic to work-operating-model; domain-design to software-engineering-library; steering-matcher to a script inside build.
- Conditional on a guard rerun: planner, cva-analysis, memory-maintenance. Deferred: memory-reflexion.
- Keep: chestertons-fence, software-engineering-library.
- Governance skills (destructive-change-safety, evidence-provenance) stay skills: the plugin format does not load `rules/` (#7885).
- Security skill changes need the security agent's review (spec Security section).

## 3. Conflicts with the in-flight seed-38 candidate (`66176c3965`, not pushed)

- Seed-38 is the pre-reconciliation P0 to P3 union. It deletes chestertons-fence and software-engineering-library, which the reconciled plan keeps.
- It deletes instead of folding. `review` still names the removed golden-principles, taste-lints, and pr-quality.
- P3 "optional pack" skills have no home in one plugin. Each needs merge, retire, or keep.
- Hermes checks for each cross-pack fold: destination pack file cap (400), guard verdict, inbound path references (`hermes_pack_checks.py`).

## 4. SWE-bench results (from the "Assess Repo vs SWE-Bench" session, hub log, read 2026-11-29 05:15Z)

Hard slice, Sonnet 5.5, 45 instances (42 clean):

| Arm | Descriptions | Rules | Template | Resolved 45 | Resolved 42 | Cost | vs bare |
|---|---|---|---|---|---|---|---|
| hard-bare-a | none | no | no | 32 | 30 | $4.81 | 1.0x |
| hard-bare-b | none | no | no | 30 | 28 | $5.08 | 1.0x |
| hard-toolkit-rules | 67 of 104 | yes | no | 29 | 27 | $10.14 | 2.1x |
| hard-toolkit-rules-full | 104 of 104 | yes | no | 31 | 29 | $10.46 | 2.1x |
| hard-forced-autoplan | 67 of 104 | yes | no | 33 | 30 | $13.27 | 2.7x |
| hard-everything | 104 of 104 | yes | yes | 30 | 27 | $10.91 | 2.2x |
| hard-candidate66 | 66 of 66 | yes | yes | 33 | 31 | $9.30 | 1.9x |

ids40 slice: bare 34 of 40 ($2.26), toolkit as shipped 34 of 40 ($3.95). everything40 grading was at 39 of 40 at 05:15Z; result not read.

Activation by serving model:

| Serving model | Runs with toolkit | Runs with a Skill call | Runs with an Agent call |
|---|---|---|---|
| claude-sonnet-5-5 only | 317 | 0 | 0 |
| gpt-6.2-sol for some or all turns | 54 | 51 | 3 |

- Correction to my earlier report: the `build` calls I attributed to hard-candidate66 came from gpt-6.2-sol fallback turns, not Sonnet. Sonnet made 0 Skill calls in every arm.
- Cost driver: mean cached context per turn 23k tokens bare, 46k to 55k with toolkit and rules; median turns 7 to 9 in all arms. Cost is passive context, not extra work.
- Listing: 29,983 chars delivered on all 4 models; 104 toolkit entries need 34,866 chars, got 23,742; 37 reduced to name only. Candidate at `66176c3965`: 29,219 chars, 66 of 66 described.
- All resolve deltas are within the bare-vs-bare noise (2 instances).

## 5. gstack comparison (garrytan/gstack at `0b7af8a`, 2026-11-29)

- 71 SKILL.md files (includes 2 test fixtures). Description mean 136 chars, median 132, max 297, total 9,688.
- Estimated listing cost: Claude Code about 11,977 chars (fits 23,750 with about 2x margin); Copilot about 17,089 chars (over the INFERRED 15,000).
- project-toolkit: 104 skills, mean description 315 chars. The gap is description length, not skill count.
- Skills are fat: median SKILL.md about 25 KB, largest design-review 85.7 KB, review 60.8 KB, ship 62.0 KB. Bodies cost nothing until invoked.
- 211 executables in `bin/` (106 bun, about 80 bash, 3 python). Skills call them by absolute path (`~/.claude/skills/gstack/bin/gstack-*`), for example review uses gstack-gate-diff, gstack-banned-terms, gstack-review-log, gstack-learnings-search.
- `gstack-skill-load` runs through Claude Code's `` !`cmd` `` load-time injection: preamble and start state are injected into the skill text before the model reads it, so the model starts from results instead of instructions it may skip. It always exits 0 so a failure cannot abort the load.
- `gstack-context-bill` measures the token bill of materials for an installed skills tree.
- Frontmatter carries `triggers:` lists and `allowed-tools` grants for the bin helpers; 2 skills set `disable-model-invocation: true`.

## Owner decisions, 2026-11-29

- Engineering skills (build, test, review) MUST fire on their own during a plain task. Activation is the goal, not only listing size.
- Adopt the gstack pattern for Claude Code: short descriptions (about 130 chars), fat bodies, logic in local helper scripts, load-time `` !`cmd` `` injection. Codex and Copilot equivalents are unknown and need a probe. Priority hosts: Claude Code and Codex (build and maintain this repo), Copilot CLI (owner's work use). Muse, Factory Droid, and others are lower priority.
- D1: the coordinator thread (2e24fc1f) runs the merges. This thread does not edit `src/claude/skills`.
- D2: merge the 18 reconciled merges first (section 2), each into its parent as a reference. Decide the other 20 of seed-38 one at a time after that. Keep chestertons-fence and software-engineering-library.
- D3: this decision counts as owner approval of the 18-merge list. Amend ADR-072 in the same PR (one plugin, merge into a parent, short descriptions plus load-time injection, skills fire on their own) and run adr-review.
- Reuse the existing eval baselines from the other threads (SWE-bench section 4, plugin eval migration #7889 and #7891). Do not rerun baselines.

## Open questions (superseded where a decision above answers them)

- Should engineering skills (build, test, review) fire on their own during a plain edit task, or stay user-invoked? Sonnet never fires them; the evals do not test activation during an edit task.
- Adopt short descriptions (about 130 chars) plus load-time `!` injection and bin helpers, as gstack does?
- Seed-38 needs owner approval and an ADR before the first removal merges (spec).
