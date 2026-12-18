---
id: ADR-131
status: accepted
date: 2026-12-17
decision-makers: [rjmurillo]
supersedes: []
superseded-by: null
explainer: null
implemented: false
review-by: 2027-03-01
---
# ADR-131: Skill catalog listing budgets and disposition rules

## Status

Accepted. The owner (rjmurillo) accepted this record and approved the Decision 5 CutList on 2026-12-01 (an owner decision relayed in a work session not readable from the repository), after `adr-review` consensus (architect and critic, 2 rounds). Decision 2 and Decision 4 text changed after those rounds, before the merge as `a7964b6809` (2026-12-03); no agent review round covers that later text. Owner acceptance of this record is the durable approval record for the CutList in Decision 5. The next review is due by 2027-03-01 (`review-by`). In Amendment 2026-12-04, Azure DevOps, the owner reversed the retire of `windows-image-updater` and `pipeline-validator` after its RoutingEval failed. Both skills are keep. Decisions 4 to 7 and the sections after them state the current record; the Amendment 2026-12-04, Azure DevOps section states the change and its evidence. Amendment 2026-12-05 changed Decision 2 item 2. Amendment 2026-12-08, Copilot listing folds, adds eight fold rows to the Decision 5 CutList, registers the 1-in-12 margin for them and the `pr` family row, and makes the Copilot CLI 15,000-char listing the design point for `src/copilot-cli/skills`. Amendment 2026-12-14, Copilot budget gate, makes that INFERRED budget a gate for `src/copilot-cli/skills`. No owner acceptance of Amendment 2026-12-14 is on record: its direction came from an orchestrator brief, and its review is the `adr-review` debate of 2026-12-14 (six seats) and a later reduced-panel review (architect and critic) of edits to its items 2, 5, and 10. The orchestrator of the work states that the goal brief of the plan chair authorizes an amendment in place, in these words: "Amend ADR-131 in place with a dated amendment if a ruling changes". That brief is not readable from the repository. By that statement, the brief authorizes an amendment; it is not an acceptance of this amendment text.

Amendment 2026-12-17 records the owner decision to retire `push-pr` and keep `validate-pr-description`.

## Context

A host shows a skill description to the model only while the skill list fits a budget. Past the budget, the host lists the skill by name only, and the model routes by name alone. This repository ships more skill text than either measured host shows. `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md` (Draft, 2026-11-28) states the problem and requires, at its line 235, an ADR before the first removal merges: "It records host listing budgets as a catalog constraint and the Disposition rules."

Folds started before this record. Five fold PRs merged between 2026-11-29 and 2026-12-01 (Decision 4). Three shorten batches merged between 2026-11-29 and 2026-11-30 (Decision 4). This record closes the gap.

Measured state at `5523943d45` (2026-12-01), from `scripts/skill_description_budget.py` run with `scripts/skill_description_budget.json`:

| Tree | Skills | ListingChars | Ceiling in the budget file |
|---|---|---|---|
| `src/claude/skills` | 92 | 25,932 | 25,932 |
| `src/copilot-cli/skills` | 91 | 25,632 | 25,632 |
| `.claude/skills` | 109 | 33,420 | 33,420 |

ListingChars uses the Copilot entry cost (93 chars of markup plus name plus description) for every tree. The Claude Code need uses its own entry cost (21 chars plus name plus description).

Spec acceptance criterion 3 asks for `src/copilot-cli/skills` at or below 15,000 ListingChars, or a design point the owner recorded. At `5523943d45` (2026-12-01) the tree is at 25,632, which is 10,632 chars over (25,632 minus 15,000). I found no record of a different design point in `.project-toolkit/` at that commit (search for "design point": the spec and two PRDs, none sets one). Phase 1 is not complete.

Terms (from the spec Ontology): Disposition, CutList, RoutingEval, and HostBudget keep the spec meaning.

## Decision

### 1. Host listing budgets are a catalog constraint

The catalog MUST fit the measured and gated Claude Code listing budget on `src/claude/skills`. A new or longer description in that tree counts against it.

The Copilot CLI budget of 15,000 chars is a target under spec criterion 3. The budget script gates `src/copilot-cli/skills` at it and reports it for the other trees (Amendment 2026-12-14, Copilot budget gate). The value stays INFERRED.

| Host | Budget | State | Source |
|---|---|---|---|
| Claude Code 2.1.332 | 30,000 listing chars (`listing_cap_chars`) | MEASURED, 2026-11-29, gated | `claude_code_listing.source` in `scripts/skill_description_budget.json`: one headless session against `src/claude` at `bba8f68c3c`, isolated HOME, no other plugin, default cap, read from the `skill_listing` attachment. Two readings gave 29,983 and 29,951 chars. |
| Copilot CLI | 15,000 chars | INFERRED, 2026-11-28, gated for `src/copilot-cli/skills` only (Amendment 2026-12-14, Copilot budget gate), reported for the other trees | `host_budgets` in the same file: largest observed full-entry total 14,915 chars across 9,390 local sessions, Copilot CLI 1.0.32 to 1.0.116 (PR #7871 evidence note). |
| Copilot CLI | 30,000 chars | DISPUTED, 2026-11-28, reported not gated | Same file: upstream source 2 says 30,000, source 1 says 15,000. |

Rules that follow from the table:

1. The Claude Code gate enforces a margin of 3,000 chars (`margin_chars`). A root may use `listing_cap_chars` minus `other_listing_chars` (6,137) minus `margin_chars`, which is 20,863 chars. `enforce` is `true` in the budget file. At `5523943d45` (2026-12-01) `src/claude/skills` needs 19,308 chars, which leaves 1,555 spare. These figures are for `src/claude/skills`, the only tree the Claude Code gate checks.
2. The measurement ran with an isolated HOME and no other plugin. Only the 3,000-char margin covers other plugins and built-in growth.
3. The Claude Code entry cost is `entry_overhead_chars` (21) plus name plus description. The value 21 holds for the plugin name `project-toolkit` only.
4. The Copilot CLI entry cost of 93 chars is `COPILOT_ENTRY_MARKUP_CHARS` (`scripts/skill_description_budget_measure.py:30`).
5. The description cap is 200 chars (`description_cap.max_chars`). At `5523943d45` (2026-12-01), `src/claude/skills` and `src/copilot-cli/skills` have 0 over-cap descriptions. `.claude/skills` has 14 grandfathered over-cap descriptions, all `ai-agents-*` skills. Whether those skills stay in the dogfood listing (spec open question 2) is not decided here.
6. The Claude Code measurement does not record the context window of its session. Spec open question 1 (design-point window) stays open. This record does not answer it.
7. The Copilot CLI budget stays INFERRED until a probe reads the cap directly. The spec asks to re-run the PR #7871 probe on each Copilot CLI version bump.

The gate is `scripts/skill_description_budget.py`. It reads `scripts/skill_description_budget.json`, prints ListingChars and fit counts per tree and host, and exits non-zero when a tree is over its ceiling or when `src/copilot-cli/skills` fails the host budget gate (Amendment 2026-12-14, Copilot budget gate). CI runs it in `.github/workflows/skill-passive-compliance.yml` (step "Run skill description budget" at line 99, command at line 100, at `5523943d45`). The pre-PR gate is "Skill Description Budget" (`scripts/validation/pre_pr_sequence.py:571`).

Ratchet rule (from the budget file): lower a ceiling in the same PR as each cut. Raise one only with a reviewed reason. No gate enforces tightening. The script has only the manual `--tighten` flag (`scripts/skill_description_budget.py:155`), so the PR reviewer owns the ratchet.

Issue references differ between sources. The spec cites #2801 and #6012 for the ratchet. The `_comment` in the budget file cites #5762 and PR #7871. This record cites both and does not choose.

### 2. Disposition rules

Every skill has one Disposition:

| Disposition | Meaning |
|---|---|
| keep | The skill stays as it is. |
| shorten | The skill stays. Its description gets shorter. |
| merge-into(target) | The skill body moves into the target skill. The skill name is removed. |
| move-to-pack(pack) | The skill ships in an opt-in Hermes pack. Packs exist only on Hermes. On other hosts the skill stays listed (move-to-pack rule below). |
| retire | The skill is removed. |

Each Disposition other than keep MUST have items 1 and 2, and item 5 when it applies:

1. **Owner approval in the CutList.** The CutList of record is the table in Decision 5, kept in this record. A new merge-into, move-to-pack, or retire entry is added by a dated amendment to this record. Shorten batches need no CutList row: the owner direction of 2026-11-29, "Shorten in eval-gated batches", covers them, and each batch passes the gates in item 2. The owner decides, not an agent.
2. **A RoutingEval.**
   - For merge-into, move-to-pack, and retire: queries aimed at the removed or moved skill MUST reach the surviving owner at no worse than baseline minus the registered margin (spec criterion 4). For retire, the surviving-owner test does not apply. The pass condition is that the wrong-route rate for queries aimed at the retired skill is no worse than baseline plus the registered margin.
   - For shorten: the RoutingEval at a lifted cap MUST pass the #7779 per-skill gate G4 (criterion 5).
   - The report gives results at the host default cap and at a lifted cap (criterion 6). At each cap it splits the correct rate by skills shown with a description and skills shown by name only (REQ-5, #7801). It records models, query count, cap setting, token totals, and wall time (criterion 10).
   - The report has a Copilot CLI arm, or states why that arm cannot run (REQ-7).
   - An owner decision may record the split or the Copilot CLI arm as debt instead. The Disposition row then names the debt.
   - The spec leaves the admitting margin to the owner at plan registration (open question 4), so the owner registers it. The owner registered it on 2026-12-05 (owner decision D5, after the `world-model-diagnostic` result was known) as 1 query run in 12. The count is the rule. The margin applies to the `world-model-diagnostic` merge-into: the after arm is no more than 1 run below the baseline arm in the pooled queries aimed at the removed skill, across models and caps. No other Disposition uses it until the owner registers it for that Disposition.

A merge-into or retire MUST also have items 3 and 4. A move-to-pack MUST have item 4 and the move-to-pack rule below:

3. **The DESIGN-007 removal checklist** (spec REQ-8): delete the source, delete the mirrors, fix references, update docs pages and triage fixtures, and run `build/scripts/build_all.py --check`. `build_all.py --check` MUST exit 0, and the orphan-reference scan MUST report no reference to the removed name outside history files (criterion 8).
4. **A release-notes line** (spec REQ-9) that names the removed or moved skill and its replacement, or "none" (criterion 9). For move-to-pack, the replacement is the pack name.
5. **Security review** by the security agent when the skill is `security-review`, `security-scan`, `security-detection`, or `threat-modeling`, for every Disposition other than keep, shorten included (spec Security section). `security-detection` now lives inside `review` (#7953).

Move-to-pack rule. A move-to-pack keeps the skill source, for two reasons:

- The Hermes pack build reads `sourceDir: "src/claude/skills"` (`templates/platforms/hermes.yaml:10`).
- The pack check `check_assignment` refuses a pack entry that names no shipped skill (`build/scripts/hermes_pack_checks.py:132-152`).

So a move-to-pack does not delete the source or its mirrors. It changes the pack assignment in `templates/platforms/hermes.yaml` and runs `build_all.py --check` to exit 0. A move-to-pack therefore does not lower ListingChars of `src/claude/skills` or `src/copilot-cli/skills`. A mechanism that removes a pack skill from the default listing of other hosts is not decided here.

A merge-into MAY name a target that does not exist yet. The RoutingEval baseline for a new target is the folded skills' own routing rate. The target's listing cost counts against the ceiling in the same PR.

Notice location. The spec says "a changelog line". The repository has no `CHANGELOG*` file at `5523943d45` (2026-12-01), so the notice location is `docs/training/install-on-every-host.md`. This deviates from the spec wording. Git history shows PR #7953 (`fb8c4a775f`) edited both `docs/training/install-on-every-host.md` and `docs/training/migrate-v0-6-to-v0-7.md`. PR #7954 (`b9404c3426`) edited the first. PR #7959 (`5523943d45`) edited both. PRs #7913 and #7919 edited neither (PR #7919 edited `docs/training/memory-and-learning.md`).

See [Decision 4](#4-record-of-merged-folds-and-shorten-batches) for the notice record for earlier folds.

A removal that changes a Hermes pack follows ADR-115 Decision 6: `templates/platforms/hermes.yaml` maps each shipped skill to one pack.

### 3. Fold order and fold plan

The owner directed that folds merge one parent per PR, so a later eval change traces to one fold without a bisect (PR #7913 and PR #7919 bodies). This record keeps that rule.

PR #7913 cites "the 18-skill merge plan" and PR #7919 cites "Fold 2 of 11". Neither list is in the tree: a search of `.project-toolkit/` and `docs/` at `5523943d45` (2026-12-01) for "18-skill" and "of 11" finds neither list. The Decision 5 CutList is the current plan of record.

### 4. Record of merged folds and shorten batches

This record notes five merged folds as owner-directed merge-into Dispositions. No owner direction authorizes accepting their evidence gaps as exceptions. The folds predate this record. Spec line 135 says no Disposition other than keep merges without a passing RoutingEval, so the gaps below were recorded as debt. Dates are ISO merge dates from `git log` on `origin/main` at `5523943d45` (2026-12-01); the evidence columns come from each PR body.

| PR | Merge commit | Merged | Folded skills | Target | Before and after arm | Default-cap arm (criterion 6) | Cost fields (criterion 10) | Gate result in the body | Notice in `install-on-every-host.md` |
|---|---|---|---|---|---|---|---|---|---|
| #7913 | `7e52b8e54d` | 2026-11-29 | `analysis-provenance` | `evidence-provenance` | Yes: targeted 14 of 14 correct in each arm; description cuts 76 of 76; neighbor controls 24 of 24. Per-skill gate G4 passed. G1 to G3 over 340 queries not run. | No (`--char-budget 80000`) | Models and query counts yes; token totals and wall time no | `build_all.py --check` exit 0; budget gate exit 0; `pre_pr.py` exit 0, FAIL 0, BLOCKED 0 | No line |
| #7919 | `0b1f6c952b` | 2026-11-30 | `memory-consolidate`, `memory-enhancement`, `curating-memories`, `memory-documentary` | `memory` | Yes: per-skill table, G4 pass for every skill | No (`--char-budget 80000`) | Models yes; token totals and wall time no | `build_all.py --check` exit 0; budget gate exit 0; `pre_pr.py` exit 0, FAIL 0, BLOCKED 0 | No line (edited `memory-and-learning.md`) |
| #7953 | `fb8c4a775f` | 2026-12-01 | `pr-quality`, `security-detection`, `taste-lints`, `golden-principles` | `review` | No (one new autoplan route scenario, R18) | No | None | `build_all.py --check` exit 0; budget gate exit 0; `pre_pr.py` exit 0 with 3 advisory findings | No line for the four children; file edited |
| #7954 | `b9404c3426` | 2026-12-01 | `style-enforcement`, `validation-authority` | `test` | No | No | None | `build_all.py --check` exit 0; budget gate exit 0; `pre_pr.py` exit 0 | Yes, by name (Muse section only) |
| #7959 | `5523943d45` | 2026-12-01 | `pr-review` | `pr-comment-responder` | No (three routing queries and two autoplan route cases retargeted) | No | None | `build_all.py --check`, budget gate, and `pre_pr.py` exit 0 | Yes, by name (Muse section only) |

This table records the evidence at the time of the original folds. That is 12 folded skills in 5 PRs at `5523943d45` (2026-12-01). 0 of 5 folds ran a RoutingEval at the host default cap. 2 of 5 folds (#7913, #7919) ran a before and after arm at a lifted cap, and 3 of 5 ran none. 9 of the 12 folded skills had no mention in `docs/training/install-on-every-host.md` at `5523943d45` (2026-12-01): `analysis-provenance`, `memory-consolidate`, `memory-enhancement`, `curating-memories`, `memory-documentary`, `pr-quality`, `security-detection`, `taste-lints`, and `golden-principles`. `docs/training/migrate-v0-6-to-v0-7.md` names `pr-quality`, so 8 of the 12 had no notice line in either file at that snapshot.

The #7919 body reports that main's `score.py` aggregate verdict for `claude-opus-5-5` is `false`, because G1 (overall correct rate) reads -0.037 on 27 queries. One query, `memory:close`, went from correct to none. The per-skill G4 gate passes.

The #7953 body states a security line: a `/review` `security` axis PASS from an independent subagent, plus a checklist line, "Security review of the diff returned OK". The line is self-attested in the PR body. `security-detection` now lives in `review`.

#7954 changed Hermes pack contents. Its body states that "the ADR-115 Decision 6 owner decision is not recorded in this PR".

#7919 flags that its fold partly reverses ADR-063, which `src/claude/skills/memory/SKILL.md` cites. This record does not amend ADR-063. The owner decides whether an amendment is needed.

Shorten batches (Disposition shorten, owner direction of 2026-11-29 in each body: "Shorten in eval-gated batches"):

| PR | Merge commit | Merged | Eval result stated in the body |
|---|---|---|---|
| #7923 | `3bd4514098` | 2026-11-29 | `claude-sonnet-5-5`, 340 queries, cap setting 80000. G1 to G3 pass per model; G4 fails no skill. The changed-skill subset diagnostic is false (84 of 87 correct before, 81 of 87 after). Cost recorded. |
| #7935 | `5dc1d90048` | 2026-11-30 | `gpt-6.2-sol`, 340 queries in 2 arms, `--char-budget 80000`. G1 to G4 PASS. 7 runs timed out; their 4 query pairs were dropped and counted (336 scored pairs). Token totals and wall time not recorded. |
| #7940 | `72629e7af9` | 2026-11-30 | `gpt-6.2-sol`, n=337 scored pairs, 134 catalog entries at char budget 80000. G1 to G4 passed. Run times recorded. |

#### Fold debt

The repository owner owned the debt for the 12 skills in the five folds above. At acceptance on 2026-12-01, the plan assigned both the RoutingEval and the missing notices to the retire PR (Decision 5). Draft PR #8001 closed without merge.

**RoutingEval debt.** PR #8013 cleared this debt on 2026-12-04. The plan called for one RoutingEval over queries for all 12 folded skills, with a before and after arm and a default-cap arm. The PR base already held all 12 folds, so the before arm used `7e52b8e54d^` (`fa2695d6d2`, 2026-11-29), the first parent of the first fold merge (#7913). All 12 folded skills have a `SKILL.md` in `src/claude/skills` at that commit. That ref also predates the three shorten batches (#7923, #7935, #7940), so a before and after difference mixes fold effects with description cuts. No cleaner ref exists, because every shorten batch merged after the first fold. The plan required the report to state this confound. The after arm used the PR head. The pass condition came from Decision 2 item 2. Queries for each folded skill had to reach its surviving owner at no worse than the before arm minus the registered margin at both caps. The plan required the report to name both refs and the result per folded skill. The debt required a passing result. No new gate enforced this condition. Draft PR #8001 ran this RoutingEval and failed it at the 80000 cap (the run files of that first fold-debt run are not committed; the PR #8013 report records the result): `review` lost routes for `security-detection` and `taste-lints`, and `test` lost routes for `style-enforcement` and `validation-authority`. PR #8013 (`d536ad6c49`, 2026-12-04) changed the `review` and `test` descriptions and reran it with the refs above. At the 80000 cap, with 3 runs per query, each folded skill reaches its owner on as many runs as before on `claude-sonnet-5-5` and `claude-opus-5-5` (93 of 99 before and after on each model). At the default cap, with 1 run per query, no folded skill scores lower than before on either model; the totals rose from 22 to 30 of 33 on Sonnet and from 24 to 31 of 33 on Opus. Report: `evals/reports/fold-debt-routing-2026-12-04.md`. The report does not split results by skills shown with a description and skills shown by name only (REQ-5); the pass condition above does not need that split. With no margin registered for the fold debt, the result passes at zero margin. The report has no Copilot CLI arm (REQ-7): `route_cli.py` drives only the Claude Code CLI.

**Notice-line debt.** PR #8097 (`6abeb51835`, 2026-12-10) cleared this debt. The [Removed skills](../../docs/training/install-on-every-host.md#removed-skills) section now lists all 12 folded skills and their replacements, each once. At `9fb483dff6` (2026-12-05), nine of the 12 folded skills still lacked a line in `docs/training/install-on-every-host.md`. Removal PRs #7966 (2026-12-02), #8000 (2026-12-04), and #8012 (2026-12-05) merged after acceptance and left the notices outstanding.

### 5. CutList and keep decisions as of 2026-12-01

The owner approved these entries on 2026-12-01 in four decision briefs (D1 to D4) of an owner work session. That session is not readable from the repository. Owner acceptance of this record is the durable approval record. This record is the one CutList of record. Amendments to it carry a date. The two rows for `windows-image-updater` and `pipeline-validator` changed by Amendment 2026-12-04, Azure DevOps. Amendment 2026-12-08, Copilot listing folds, adds eight merge-into rows in its own table; those rows are part of this CutList.

| Skill or family | Disposition | Replacement | Admitting RoutingEval | Status |
|---|---|---|---|---|
| `windows-image-updater` | keep (Amendment 2026-12-04, Azure DevOps; was retire, approved 2026-12-01) | not applicable | not applicable. The retire RoutingEval failed: `evals/reports/ado-skill-retire-routing-2026-12-04.md` | Approved 2026-12-04. The owner chose keep after the retire failed its RoutingEval. |
| `pipeline-validator` | keep (Amendment 2026-12-04, Azure DevOps; was retire, approved 2026-12-01) | not applicable | not applicable. The retire RoutingEval failed: `evals/reports/ado-skill-retire-routing-2026-12-04.md` | Approved 2026-12-04. The owner chose keep after the retire failed its RoutingEval. |
| `pr-comment-responder`, `pr-babysit`, `maintainer-review`, `reviewer-findings`, `takeover`, `modernize` | merge-into(`pr`, a new target) | `pr` | `evals/reports/pr-family-fold-routing-2026-12-11-round4.md`: PASS (round 4, 2026-12-11, frozen 197-character `pr` description, sonnet and opus 5.5, default cap and `--char-budget 80000`). Main pool 87 of 96 after against 91 before, floor 83. Held-out pool 72 of 72 after against 72 before, floor 66, from a fresh writer that saw only the pre-fold descriptions. The 2026-12-10 report (`evals/reports/pr-family-fold-routing-2026-12-10.md`) failed the held-out pool at 61 of 72 and 55 of 72 against floor 66, and stands as history. Caveats from the report: the main pool is training data, tuned across rounds 1 to 3. `pr-babysit` fell from 22 of 24 to 16 of 24 on it, and 8 of the 9 main misses are `pr-babysit` rows. The held-out before arm also scored 72 of 72, so the pass shows the fold lost nothing on that pool, not that it improved. The frozen text had no dev run of its own. Debt: Copilot CLI arm (REQ-7) and shown-versus-name-only split (REQ-5), no harness; owner: the repository owner; trigger: none set. | Admitted 2026-12-11 on the round 4 PASS and owner decision D6 (2026-12-11; the owner answered "A: Approve, add record" in the parent session, and the record file holds the reason only), which approves the round 4 `pr` skill tree. The tree is the third first whole-corpus pass of the change, so ADR-127 decision 9 hands the verdict to the owner. The approval is recorded in `evals/skill-rewrites/pr/owner-decision.json` and honored under ADR-127 Amendment 2026-12-11. Git identity cannot prove a human wrote that record, so the PR body cites D6 and reviewers check the citation. The candidate receipt has `served_model_verified` false, because the traces name no model. Measured: `src/copilot-cli/skills` ListingChars 14,710 on 2026-12-11, by `scripts/skill_description_budget.py --budget-file scripts/skill_description_budget.json`. Debt: `pr-test-analyzer` is eval-gated and still names `pr-comment-responder` in its handoff (its Failure modes and handoff section and its Recommended next line, in `src/claude/agents/pr-test-analyzer.md`); the rename waits for agent evidence (ADR-127 agent evidence gate), as `analyst` does for `prose-self-check`. Owner: the repository owner. Trigger: none set. |
| `pr-autofix` | merge-into(`pr-babysit`) | `pr-babysit` | None | Merged in #7963 (`a17f747a87`, 2026-12-01), before this record merged in #7961. Amended 2026-12-04, see Amendment 2026-12-04, world-model-diagnostic. |
| `negotiation`, `business-strategy`, `work-operating-model`, `slo-designer`, `chaos-experiment` | keep | not applicable | not applicable | Approved. The owner chose to keep these five niche skills. Amendment 2026-12-04, world-model-diagnostic: `world-model-diagnostic` left this row. |
| `world-model-diagnostic` | merge-into(`work-operating-model`) | `work-operating-model` | `evals/reports/world-model-diagnostic-fold-routing-2026-12-04.md`: 3 of 3 diagnostic queries reach `work-operating-model` against a 3 of 3 baseline, 2 models, 2 caps. Held-out queries 11 of 12 against a 12 of 12 baseline. Not run: Copilot CLI arm, shown-versus-name-only split. | Owner direction for PR #8012. Admitted 2026-12-05 (owner decision D5): held-out 11 of 12 is within the registered 1-in-12 margin, on the limit. The Copilot CLI arm and the shown-versus-name-only split are recorded debt. Rollback is a revert of the fold PR plus `build_all.py`. Amended 2026-12-05, see Amendment 2026-12-05 (sonnet at 80000 scored 2 of 3 on held-out). |
| `push-pr` | retire | `ship` for PR publication | [RoutingEval](../../evals/reports/push-pr-retire-routing-2026-12-17.md) failed Round 1 and passed Round 2. Zero wrong routes in 24 target runs per arm in Round 2. Copilot CLI arm remains unmeasured. | D20 Option B and D23 Option A, 2026-12-17. Retire after PR #8151 settles. |

Details:

1. **Keep `windows-image-updater` and `pipeline-validator` (Amendment 2026-12-04, Azure DevOps).** PR #7628 (`08c7906db2`, 2026-11-26) moved both into the Hermes pack `azure-devops`. Their only Hermes pack is `src/hermes/project-toolkit-azure-devops/`, which holds exactly these two skills. The pack entry is the `azure-devops` key in `templates/platforms/hermes.yaml` (2026-12-04). On 2026-12-01 the owner approved retire, with "none" as the replacement. Usage evidence for the two skills is not recorded in this record. The retire RoutingEval in draft PR #8001 failed every cell: after the removal, queries aimed at the two skills went to a wrong skill on 5 of 12 runs (`claude-sonnet-5-5`) and 8 of 12 runs (`claude-opus-5-5`), at the default cap and at the 80000 cap, against 0 of 12 before. The wrong routes went to `pr-babysit`, a pull request watcher with no pipeline validation or image update steps, and to `autoplan` and `analyze`. PR #8001 closed without merge on 2026-12-04. On 2026-12-04 the owner chose keep. Both skills, their mirrors, and the `azure-devops` pack stay. No other alternative is recorded: a neighbor-description edit, as PR #8013 used for the fold debt, was not tried for this retire.
2. **PR workflow family.** The family becomes two skills. `pr` handles one PR. A second skill handles many PRs. `pr-review` already folded into `pr-comment-responder` in #7959. The skill `pr` does not exist in `src/claude/skills` at `5523943d45` (2026-12-01), so the fold creates it. `pr-autofix` existed there. Amendment 2026-12-04, world-model-diagnostic: `pr-autofix` folded into `pr-babysit` in #7963, so the many-PR skill is `pr-babysit` until the `pr` fold decides otherwise.
3. **Five niche skills.** The owner chose keep. Each stays in the catalog at its current listing cost. Amendment 2026-12-04, world-model-diagnostic: the original list held six. `world-model-diagnostic` left it (see Amendment 2026-12-04, world-model-diagnostic).

### 6. Effect on the proposed ADR-115 amendment (issue #7591)

ADR-115 line 31 states a proposed amendment of 2026-11-25 for issue #7591, "not in force". Issue #7591 is open at 2026-12-01 ("task(hermes): decide delivery pack capacity and Azure DevOps migration"). The proposed layout names an `azure-devops` pack at ADR-115 line 128. Lines 137, 138, 140, 207, and 209 also name it. The pack is not an accepted part of ADR-115. It ships in `templates/platforms/hermes.yaml:78-80` since #7628. #7628 added the `azure-devops` pack before the owner ruled on #7591; ADR-115 line 31 still states the four-pack table.

In Amendment 2026-12-04, Azure DevOps, Decision 5 keeps both skills, so the `azure-devops` pack stays in `templates/platforms/hermes.yaml` and this record withdraws nothing from the #7591 proposal. Whether the pack is part of ADR-115 is the #7591 question, and the owner rules on it. This record does not amend accepted ADR-115, and it does not edit ADR-115. Hermes users who installed the pack take no step.

### 7. Interaction with ADR-127 and ADR-110

**ADR-127 (workflow skills are script drivers).** ADR-127 Decision 1 requires a skill to be a `driver` when its instructions tell the model to run a push, a merge, a branch delete, a history rewrite, or a write to an external service. It names creating or editing a PR, an issue, or a comment as a write to an external service. ADR-127 Decision 2 limits a driver `SKILL.md` to 12 KiB and puts detail in `references/`. Decisions 2 to 6 and 8 bind driver skills.

- The `pr` `SKILL.md` MUST be at most 12 KiB. The six source `SKILL.md` files total 98,191 bytes at `5523943d45` (2026-12-01) (`pr-comment-responder` 22,878; `pr-babysit` 14,096; `maintainer-review` 13,276; `reviewer-findings` 23,634; `takeover` 7,143; `modernize` 17,164). The fold therefore moves most text into `references/`.
- INFERRED: `pr` falls under Decision 1, because the family comments on and acts on PRs. This record did not read each source skill against Decision 1.
- A fold is a gated change under ADR-127 Decision 7: it moves sections into `references/`.
- A new skill that lands beside a deleted one may be a rename, so it is gated. ADR-127 Decision 7 and ADR-057 line 340 name the old runner's `--renamed-from` (`scripts/eval/eval-prompt-change.py`) for that eval. That runner contract is superseded for skills (see the amendment item below). The receipt contract anchors the comparison on a baseline pass of the unchanged skill at the base commit (ADR-057 line 427), and it states no procedure for a new skill with predecessors.
- The check computes the baseline tree hash from the new skill directory at the merge base (`scripts/validation/check_skill_rewrite_evidence.py:266`). It refuses a pass set with no baseline that holds that tree (`scripts/validation/skill_rewrite_receipt.py:306-307`). For `pr` the directory does not exist at the merge base, so the check has no baseline shape for six predecessors. The `pr` fold PR owns this gap: it changes the check to accept a predecessor baseline, or it reports the check result as failed with the reason. This record does not change the check. The PR body names the six predecessors and both refs. The check (`scripts/validation/check_skill_rewrite_evidence.py`) does not verify the predecessor name. A reviewer reads it from the PR body. A rewrite split into a delete PR and a later add PR is not detected. A reviewer owns that case. Any deletion in the PR gates every new skill in it.
- The ADR-127 gated-change eval and the RoutingEval are two artifacts. The RoutingEval is the description-routing harness (`evals/skill-description-routing/route_cli.py` and `score.py`, from the fold PR bodies). The ADR-127 evidence is a frozen case tree `evals/skills/<name>/` plus per-pass skillopt receipts (`receipt.json` schema 2 and `aggregate-result.json`) under `evals/skill-rewrites/<name>/<pass>/`, whose floors the check recomputes (`scripts/validation/check_skill_rewrite_evidence.py:40-51`). The `pr` fold needs both.
- Whether the ADR-127 check ran on the five fold PRs: it sits in the pre-PR sequence (`scripts/validation/pre_pr_sequence.py:586`, "Skill Rewrite Evidence (ADR-127)"). Each of the five bodies reports `pre_pr.py` exit 0. None names this gate or a results file. That it ran is INFERRED from the exit codes.
- ADR-127 Amendment 2026-11-28 supersedes in part Decisions 7 and 9 (runner command, scenario location, results file, identity block) when ADR-057's PR C1 merges. C1 merged as #7891 (`e1e9b557f8`, 2026-11-28), so the amendment is in effect.
- ADR-127 does not set a catalog size or a listing budget. This record owns those.

**ADR-110 (capability ownership DAG).** ADR-110 Decision 4 lists six invariants a gate may refuse: one canonical owner per capability name, every `depends-on` name resolves to some `owns` entry, no node depends on a capability it owns, an acyclic edge set, no projection owns an unowned capability, and a deprecated node requires `replaced-by`. Decision 5 says a file with no `capability` block is not a node.

1. At `5523943d45` (2026-12-01) `pr-comment-responder` declares `owns: [review-conversation, review-thread-closure]`, and `pr-babysit` declares `depends-on` for both. When both fold into `pr`, `pr` takes the `owns` entries, and the `depends-on` lines inside the folded set are removed. Otherwise invariant 1, 2, or 3 fails.
2. `pipeline-validator` declares `depends-on: untrusted-content-handling` and owns nothing. Decision 5 keeps it (Amendment 2026-12-04, Azure DevOps), so its node stays. A retire of a node like it removes the node and leaves no unresolved edge in the owner direction.
3. The gate is `scripts/validation/check_capability_graph.py`. `STATUSES` is `active`, `sunset`, `deprecated`, `retired` (line 120). A node with status `sunset` or `deprecated` needs `replaced-by`, or both `replacement-platform` and `replacement-owner` (lines 260 to 264). Status `retired` has no such rule. A retire with replacement "none" therefore deletes the node with its `SKILL.md`, or sets `status: retired`.

## Prior Art Investigation

### What Currently Exists

- `scripts/skill_description_budget.py` and `.json` hold the ratchet, the Claude Code budget, and the host budgets.
- DESIGN-007 (catalog prune M1) and DESIGN-018 (M2) hold the removal checklist the spec reuses.
- Five merged folds and three merged shorten batches (Decision 4).

### Historical Rationale

Epic #1944 (Skill Catalog Triage, closed) deleted skills through design documents. The spec of 2026-11-28 keeps that shape and adds host budgets and evals. The owner directed on 2026-11-28 to shrink the number of skills and the descriptions of the surviving skills, and to spend tokens on evals to keep the catalog usable (spec, "Direction of record").

### Why Change Now

Five folds merged without this record. On 2026-12-01, 8 more skills are on the CutList of Decision 5 (2 retire, 6 merge-into). Amendment 2026-12-04, world-model-diagnostic adds one merge-into row and corrects another. Amendment 2026-12-04, Azure DevOps changed the 2 retire rows to keep. Each further removal changes plugin consumers. The spec requires this ADR before the first removal merges.

## Rationale

### Alternatives Considered

| Option | Pros | Cons |
|---|---|---|
| A. Record budgets as a catalog constraint with Disposition rules (chosen) | One rule set serves all hosts. The gate already exists and enforces the Claude Code budget. Each removal has the same checklist. | Every cut needs an eval run, which costs tokens and time. |
| B. Raise host budgets by configuration | No skill removal. | This repository cannot set the environment of plugin consumers (spec Out of scope). Claude Code `skillOverrides` helps only users who set it, and does nothing for Copilot CLI. |
| C. Let each fold PR decide with no shared record | No new ADR work. | Five folds already show the cost: the evidence differs by PR (Decision 4), and a retire has no rule for packs or release notes. |
| D. Host dynamic skill retrieval | Could remove the budget limit on Copilot CLI. | The spec marks it Deferred. The behavior of `COPILOT_DYNAMIC_RETRIEVAL_SKILLS` is unread. |

### Trade-offs

Each cut removes a skill name that a consumer may type. The eval gate lowers the risk of a routing loss but does not remove it. The owner accepts that trade for a catalog that fits the hosts.

## Amendment 2026-12-04, world-model-diagnostic

Two CutList rows changed. The amendment edited the record in place and left `status` at `proposed`. The Status section records the owner acceptance of 2026-12-01.

1. **`world-model-diagnostic` moves from keep to merge-into(`work-operating-model`).** Owner direction for PR #8012, given in a later decision brief than D1 to D4 of 2026-12-01 and not readable from the repository: fold the skill and amend this record in the same PR, with a RoutingEval. The decision replaces the 2026-12-01 choice to keep six niche skills. Five niche skills stay at keep: `negotiation`, `business-strategy`, `work-operating-model`, `slo-designer`, `chaos-experiment`. The fold PR is #8012. The PR body carries the RoutingEval result for the three `work-operating-model:diagnostic-*` rows, which retarget the three removed `world-model-diagnostic:*` rows at the surviving owner. This is the merge-into condition of Decision 2 item 2, run for one fold. Result at `d536ad6c4` (2026-12-04) as the before ref: 3 of 3 diagnostic queries reach `work-operating-model` in the after arm, against 3 of 3 to `world-model-diagnostic` in the before arm, for `claude-sonnet-5-5` and `claude-opus-5-5` at the host default cap and at 80000 (`evals/reports/world-model-diagnostic-fold-routing-2026-12-04.md`). The first run with the description unchanged scored 1 of 3, 0 of 3, 1 of 3, and 1 of 3, so the fold PR adds the diagnostic trigger to the `work-operating-model` description (185 characters, no budget change). The first-run order is sonnet default, sonnet 80000, opus default, opus 80000, and its rows are committed under `first-run/` in the report folder. The description was tuned against those 3 queries, so 3 more held-out queries were scored after it froze: 11 of 12 reach `work-operating-model` against a baseline of 12 of 12, and the miss is one `analyze` pick (sonnet at 80000). Two Decision 2 report parts did not run: the Copilot CLI arm (`route_cli.py` starts `claude --print` and the repository holds no Copilot CLI routing harness, REQ-7) and the split of the correct rate by skills shown with a description and skills shown by name only (REQ-5). Each query set has 3 queries per skill, a small sample. The fold PR adds its notice lines to `docs/training/install-on-every-host.md` (item 4) and runs the removal checklist (item 3).
2. **`pr-autofix` leaves the keep row.** The 2026-12-01 row kept `pr-autofix` as the many-PR skill. PR #7963 (`a17f747a87`, 2026-12-01) folded it into `pr-babysit` before this record merged in #7961. The row now states that fact and leaves the `pr` family row unchanged. This amendment does not decide where the many-PR capability lives after the `pr` fold.

The folds in this amendment came after the [Decision 4 snapshot](#4-record-of-merged-folds-and-shorten-batches).

## Amendment 2026-12-04, Azure DevOps: keep the two Azure DevOps skills

Owner decision of 2026-12-04 (rjmurillo): keep `windows-image-updater` and `pipeline-validator`, which reverses the retire approved on 2026-12-01. Evidence: the retire RoutingEval (Decision 2 item 2) in draft PR #8001 compared the catalog at `8ccc4a30f8` (2026-12-03) with the same catalog without the two skills, 4 queries with 3 runs each, at the default cap and at the 80000 cap. No margin is registered for this Disposition, so the run used the harness margin, +0.03 on the wrong-route rate. Observed: +0.417 (`claude-sonnet-5-5`) and +0.667 (`claude-opus-5-5`) at both caps; every cell failed (`evals/reports/ado-skill-retire-routing-2026-12-04.md`). It also fails at zero margin and at 1 query run in 12: 5 and 8 wrong routes of 12, against 0 of 12 before. PR #8001 closed without merge on 2026-12-04. Changes in this record: the two Decision 5 rows are keep and Detail 1 states the reversal; Decision 6 keeps the `azure-devops` Hermes pack and leaves the #7591 proposal unchanged; [Decision 4](#4-record-of-merged-folds-and-shorten-batches) records the fold debt; Decision 2, Decision 7, Prior Art, Consequences, Impact, and Implementation Notes no longer state the retire. The rules of Decisions 1 to 3 and the other CutList rows do not change.

## Amendment 2026-12-05

Owner decision D5 of 2026-12-05 (a later decision brief than D1 to D4 of 2026-12-01, not readable from the repository) changed Decision 2 item 2 and the `world-model-diagnostic` CutList row.

1. Decision 2 item 2 states the registered margin and its scope.
2. The `world-model-diagnostic` row is Admitted. The pooled held-out result of 11 of 12 against 12 of 12 sits on the limit. Sonnet at 80000 scored 2 of 3 on the held-out queries.
3. The Copilot CLI arm (REQ-7) and the shown-versus-name-only split (REQ-5) are recorded debt for this fold. Owner: the repository owner. Trigger: none set.

## Amendment 2026-12-08, Copilot listing folds

Owner decisions 2026-12-08 D1, D2, and D3 (rjmurillo), given as decision briefs in a work session not readable from the repository. These labels are not the D1 to D5 of 2026-12-01 and 2026-12-05. This amendment is their durable record.

Trigger, observed on the owner's machine only (not reproducible from this repository). Copilot CLI 1.0.123 printed: "301 of 318 skills exceeded the 15,000-character skill prompt budget and were partially or completely redacted. Set SKILL_CHAR_BUDGET to adjust (too many skills can degrade model performance)." The text `of <N> skills exceeded the <N>-character skill prompt budget` (the binary holds placeholders where `<N>` stands) is in `~/.cache/copilot/pkg/linux-x64/1.0.123/prebuilds/linux-x64/runtime.node` on that machine on 2026-12-08, and a search of the 1.0.122 runtime found no match. On 2026-12-08 a `copilot -p` run from an ai-agents worktree at the default budget sent 52 skills with a description (14,909 chars of entries) and the rest by name only. With `SKILL_CHAR_BUDGET=1000000` the same run sent all 227 skills it found (88,647 chars), which include the owner's personal and other plugin skills. Both runs read the request `instructions` from `~/.copilot/logs` at `--log-level all`.

1. **D1: no budget raise.** The owner rejected a raised `SKILL_CHAR_BUDGET`. ubuntu-machine-config PR #496 (`a053a204c9`, 2026-12-08) reverted PR #495, which had set it to 200,000. Owner direction: the fix is part of the folding effort, "fold agents and fold skills, otherwise the budget per skill is too small to be effective". The 15,000-char Copilot CLI listing becomes the design point for `src/copilot-cli/skills` under spec criterion 3. The 2026-12-08 observation supports 15,000 as the 1.0.123 default on one machine; the Decision 1 rows and their INFERRED and DISPUTED states stay as written for earlier versions, and the budget stays reported, not gated, until the gate PR below.
2. **D2: eight new merge-into rows.** The rows below join the Decision 5 CutList as approved in direction, not admitted. Decision 2 binds each: a RoutingEval that passes its gates, the removal checklist, and a notice line in `docs/training/install-on-every-host.md`. Decision 3 binds the order: one parent per PR. The security row also needs the security-agent review of Decision 2. Each fold PR runs the Copilot CLI arm and the shown-versus-name-only split of Decision 2 item 2 if a harness exists by then; otherwise the PR records both as debt, as Amendment 2026-12-05 did for `world-model-diagnostic`.
3. **D2 rejections.** The owner declined four proposed families on 2026-12-08. They stay keep: `skillforge` with `skillify`, `skillopt`, `skill-bootstrap`, `skill-doctor`, `prompt-engineer`; `decision-critic` with `decision-question`, `pre-mortem`, `buy-vs-build-framework`, `programming-advisor`; `analyze` with `code-qualities-assessment`, `quality-grades`, `cva-analysis`, `domain-design`; `ship` with `push-pr`, `validate-pr-description`.
4. **D3: margin.** The 1-in-12 margin of Amendment 2026-12-05 (1 query run in 12, pooled across models and caps) is registered for the eight rows below and the `pr` family row. This extends the Decision 2 item 2 scope, which named `world-model-diagnostic` only.

Measured state at `dd00f7956` (2026-12-08), from `scripts/skill_description_budget.py` with `scripts/skill_description_budget.json`: `src/copilot-cli/skills` holds 86 skills at 24,199 ListingChars (93 chars of markup per entry, Decision 1 item 4), which is 9,199 over 15,000. `.claude/skills` holds 104 skills at 29,695.

Estimated savings are the ListingChars of the entries each fold removes, with the target entry unchanged. The eight new rows remove 22 entries, 6,205 chars. The `pr` family row keeps `pr-babysit` as the many-PR skill (Decision 5 Detail 2), removes the five other entries (1,437 chars), and adds a new `pr` entry of about 280 chars, so it saves about 1,157. About 1,837 chars must still come from shorter descriptions, gated by RoutingEval as Decision 2 states. The 1,157 estimate assumes `pr-babysit` stays. The unadmitted `pr` fold branch of 2026-12-10 also folds it, as the Decision 5 row names it, which departs from the keep in Decision 5 Detail 2, and measured 1,446 chars (`src/copilot-cli/skills` 19,417 at `bfa03762d` to 17,971 at `2c6b107ef`, 2026-12-10). That fold failed its RoutingEval (Decision 5), so no saving is banked and the 1,837 and 2,146 figures below stand until an admitted fold changes them. After the context row split below (2026-12-08), `context-optimizer` stays: the folds remove 21 entries, 5,896 chars, and about 2,146 chars must come from shorter descriptions. If a fold grows its target description, the fold PR reports the net saving, and the remaining trim grows by the same amount.

| Skill or family | Disposition | Replacement | Admitting RoutingEval | Estimated listing saving | Status |
|---|---|---|---|---|---|
| `memory-gate`, `memory-maintenance`, `memory-reflexion` | merge-into(`memory`) | `memory` (`memory-search` stays) | `evals/reports/memory-family-fold-routing-2026-12-09.md`: pass, tuned retargeted pool 36 of 36 reach `memory` against a 35 of 36 baseline, held-out retargeted pool 20 of 24 against 20 of 24, sonnet and opus 5.5, default cap and 80000. The first run failed (30 of 36 against 35 of 36); one description tune followed. A separate sonnet subagent wrote the held-out set from the pre-fold descriptions only, before any scored run. The pools are 9 and 6 queries. The 1-in-12 margin is 3 runs on the 36-run pool and 2 runs on the 24-run held-out pool. Every held-out miss is `held:gate-1`, which picked `chestertons-fence` in both arms. The 3 own `memory` queries are uninformative: no skill started in 23 of 24 rows, in both arms. Debt: Copilot CLI arm (REQ-7) and shown-versus-name-only split (REQ-5), no harness; owner: the repository owner; trigger: none set. | 922 (the 1,227 four-skill estimate less the 305-char `memory-search` entry). Measured net 983 for the family: 921 from the three removed entries, 2 from the `memory` description, and 60 from the `memory-search` description; `src/copilot-cli/skills` ceiling 22,322 at `e38367164` (2026-12-08) to 21,339 at `a01085110` (2026-12-08) | Admitted 2026-12-09 under the owner's 2026-12-08 fold direction, which admits this row on a passing RoutingEval. Fold PR #8084. Evaluated `memory` description at `fc112ca5c` (2026-12-08). Removal checklist: `build_all.py --check` exit 0, no retired tree left in any mirror, notice in `docs/training/install-on-every-host.md`. Control regression, recorded, outside Decision 2 item 2: the neighbor-control pool fell from 18 of 20 to 17 of 20 runs. The one added miss is `research:verbatim` (2 of 4 to 1 of 4), which picked no skill; the `research` description is the same in both arms. Rollback is a revert of the fold PR plus `build_all.py`. |
| `memory-search` | keep | None | Not a fold. Its 3 queries ran as controls in the eval above: 12 of 12 in both arms, and its 2 held-out queries 8 of 8 in both arms. | 60 (description 199 to 139 chars in this PR, counted in the row above) | Keep, decided 2026-12-08 in the fold brief for PR #8084, which is not stored in the repository. The architect, qa, and security agents name `memory-search`, and each has a case tree under `evals/agents/`. Folding it changes those agents, and `check_skill_rewrite_evidence.py` (ADR-127 decision 9) then needs live agent evidence. ADR-057 Amendment 2026-12-02 item 6 bars live evaluations before A3 without separate owner authorization and independent safety approval. Its description is 139 chars at `a01085110` (2026-12-08). |
| `planner`, `requirements-interview`, `execution-plans` | merge-into(`plan`) | `plan` (`spec` stays) | `evals/reports/planner-fold-routing-2026-12-09.md`: pass, tuned pool 33 of 36 reach `plan` against a 33 of 36 baseline, held-out pool 24 of 24 against 24 of 24 (baseline at ceiling), sonnet and opus 5.5, default cap and 80000. The first run failed (27 of 36 against 33 of 36); one description tune followed, then a held-out set written after the freeze by the description author, so it shares the round-0 failure shapes. The pools are 9 and 6 queries: the 3-run margin equals one query that misses in all 4 runs. Debt: Copilot CLI arm (REQ-7) and shown-versus-name-only split (REQ-5), no harness; owner: the repository owner; trigger: none set. | 830 (measured net 811: the `plan` description grew 19 chars; `src/copilot-cli/skills` ceiling 23,133 at `efdcb043f` (2026-12-08) to 22,322 at `0a807c707` (2026-12-08)) | Admitted 2026-12-09 under the owner's 2026-12-08 fold direction, which admits this row on a passing RoutingEval. Fold PR #8080. Evaluated `plan` description at `21dff6d49` (2026-12-08). Removal checklist: `build_all.py --check` exit 0, no retired tree left in any mirror, notice in `docs/training/install-on-every-host.md`. Control regression, recorded, outside Decision 2 item 2, which binds queries aimed at a removed skill: `pre-mortem:verbatim` fell from 10 of 16 to 7 of 16 runs; the `pre-mortem` description did not change, and the query has no object. Rollback is a revert of the fold PR plus `build_all.py`. |
| `doc-accuracy`, `codebase-documenter`, `api-doc-authoring`, `prose-self-check`, `fix-markdown-fences` | merge-into(`technical-writing`) | `technical-writing` | `evals/reports/technical-writing-fold-routing-2026-12-08.md`: pass, sonnet and opus 5.5 at the default cap and 80000. Folded queries 55 of 56 against a 55 of 56 baseline; held-out set 2, written after the tune, 56 of 60 against 57 of 60 (1 run below, 5 allowed). On the first set and held-out set 2, each removed skill stays within 1 run in 12 of its own baseline. Held-out set 1, the tuning signal, ends 52 of 60 against 54 of 60 (2 below, 5 allowed), with `doc-accuracy` still 10 of 12 against 12 of 12. One description tune followed a round that passed pooled but put `doc-accuracy` 2 runs below baseline on held-out set 1. Controls 38 of 40 in both arms. Debt: Copilot CLI arm (REQ-7) and shown-versus-name-only split (REQ-5), no harness; owner: the repository owner; trigger: none set. Also debt: analyst names prose-self-check; rename waits for agent evidence (`src/claude/agents/analyst.md:45`, ADR-127 agent evidence gate). | 1,386 (measured net 1,374: the `technical-writing` description grew 12 chars; `src/copilot-cli/skills` ceiling 22,322 at `e38367164` (2026-12-08) to 20,948 at `a69213ee9` (2026-12-08)) | Admitted 2026-12-08 under the owner's 2026-12-08 fold direction, which admits this row on a passing RoutingEval. Fold PR #8082, fold commit `6f3f0ccd7` (2026-12-08). Hermes pack membership is unchanged from main: `technical-writing` stays in quality. The doc-accuracy scanner (`doc_accuracy.py` and its four helpers) ships with `test`, beside its delivery-pack Gate 5 caller, so no pack refers across packs; the procedure text stays in `technical-writing/references/`. Removal checklist: `build_all.py --check` exit 0 at `a69213ee9` (2026-12-08), orphan scan with no finding that names a folded skill, notice line in `docs/training/install-on-every-host.md` (`6f3f0ccd7`). |
| `context-gather`, `context-hub-setup` | merge-into(`research`) | `research` | `evals/reports/context-fold-routing-2026-12-08.md`: folded first set 24 of 24 reach `research` against a 24 of 24 baseline; 10 held-out queries from an independent writer (a separate subagent that saw only the pre-fold descriptions) 38 of 40 against 36 of 40, the +2 all from `research:held-gather-3` ("Research first, no code yet."); sonnet and opus 5.5, default cap and 80000, no tuning round. The first set's 6 folded queries were exposed to the 3 tunes of the first attempt, so the held-out pool is the clean signal. Debt, recorded under D2 above: no Copilot CLI arm and no shown-versus-name-only split, because no harness compares catalogs on Copilot CLI. Owner: the repository owner. Trigger: none set. Non-gating own-row regression, recorded: own `research` queries fell from 10 of 12 to 7 of 12, 3 runs below; Decision 2 item 2 applies the margin to queries aimed at the removed skills, not to the surviving skill's own queries. After-arm misses: `claude-api` 2, `analyze` 1, no `Skill` call 2. Owner: the repository owner. Trigger: the next edit of the `research` description re-runs the three own rows. Revisit criterion: if the own rows stay below 10 of 12 at that re-run, retune the `research` description or revert this fold. | 537 (measured 548 with the 5-char shorter `research` and the 6-char shorter `context-optimizer` descriptions: `src/copilot-cli/skills` 22,322 at `e38367164` (2026-12-08) to 21,774) | Admitted 2026-12-08 on merge of the fold PR, on condition that the owner accepts the orchestrator debt below at merge; without that acceptance the fold waits for the orchestrator receipt: RoutingEval passed at the 1-in-12 margin (D3), removal checklist run (`build_all.py --check` exit 0; `orphan-ref-validator` `scan.py` at the branch head reports the same 63 findings as `origin/main` `e38367164`, and none names `context-gather` or `context-hub-setup`), notice line in `docs/training/install-on-every-host.md`. One reference stays, as debt the owner has not accepted: the orchestrator agent's "Graceful degradation" line still names `context-gather` (`templates/agents/partials/orchestrator-pre-close-sequence.mustache:42`). `evals/agents/orchestrator/` holds a case tree, so `scripts/validation/check_skill_rewrite_evidence.py` gates an edit to it and needs an agent eval receipt; it failed the pre-PR gate `Skill Rewrite Evidence (ADR-127)` when this fold first edited the line. Owner: the repository owner, who decides at merge whether to accept this debt or fund the orchestrator receipt first. Trigger: the next gated orchestrator change. Split from the three-skill row by owner direction 2026-12-08 after the first attempt failed. Rollback is a revert of the fold PR plus `build_all.py`. |
| `context-optimizer` | keep (was merge-into(`research`), approved in direction 2026-12-08) | not applicable | not applicable. The three-skill merge-into failed its RoutingEval: `evals/reports/context-fold-routing-2026-12-08/first-attempt/report.md` (held-out 20 of 24 against 23 of 24, 3 runs below; misses went to `memory-search` or made no `Skill` call). | 0 (its description is 6 chars shorter; the saving counts in the row above) | Kept by owner direction 2026-12-08, which split the row. Its description now points gathering at `research`. The `skillforge` and `prompt-engineer` descriptions keep their pointers at `context-optimizer`. |
| `security-scan`, `threat-modeling`, `codeql-scan` | merge-into(`security-review`) | `security-review` | None yet | 842 | Approved in direction 2026-12-08, not admitted. Needs the security-agent review. |
| `metrics` | merge-into(`observability`) | `observability` | `evals/reports/metrics-fold-routing-2026-12-08.md`: tuned 12 of 12 before, 12 of 12 after; 6 held-out queries pooled 16 of 24 before, 14 of 24 after, on the margin read as 2 runs in 24. Debt, recorded under D2 above: no Copilot CLI arm and no shown-versus-name-only split, because no harness compares catalogs on Copilot CLI (search of `evals/` and `scripts/eval/`, 2026-12-08). Owner: the repository owner. Trigger: none set. | 271 | Admitted 2026-12-08, PR #8076: RoutingEval passed at the 1-in-12 margin (D3), removal checklist run (`build_all.py --check` exit 0, orphan scan clean for `metrics`), notice line in `docs/training/install-on-every-host.md`. |
| `github-url-intercept` | merge-into(`github`) | `github` | `evals/reports/github-url-intercept-fold-routing-2026-12-08.md`: pass, URL queries 12 of 12 against a 12 of 12 baseline, held-out 12 of 12 against 12 of 12 (sonnet and opus 5.5, default cap and 80000). Debt: Copilot CLI arm (REQ-7) and shown-versus-name-only split (REQ-5), no harness; owner: the repository owner; trigger: none set. | 255 (measured net 246: the `github` description grew 9 chars) | Admitted 2026-12-08 under the owner's 2026-12-08 fold direction, which admits this row on a passing RoutingEval. Fold PR #8077, fold commit `72677928e` (2026-12-08). |
| `reflect`, `checkpoint` | merge-into(`retrospective`) | `retrospective` | `evals/reports/reflect-checkpoint-fold-routing-2026-12-08.md`: tuned pool 39 of 44 reach `retrospective` against a 40 of 44 baseline, held-out pool 24 of 24 against 24 of 24 (baseline at ceiling), 2 models, 2 caps. The first run failed (29 of 44 against 39 of 44); one description tune followed, then a held-out set written after the freeze. Not run: Copilot CLI arm, shown-versus-name-only split. | 548 (measured 544, `src/copilot-cli/skills` 24,199 at `dd00f7956` to 23,655 at `97d1c54c0`) | Admitted 2026-12-08 on merge of PR #8078: the tuned pool is 1 run below baseline, on the registered 1-in-12 limit (D3). Debt: the Copilot CLI arm and the shown-versus-name-only split. Non-gating control regression, recorded: the `retrospective:systemic-correction` control fell from 2 of 4 to 0 of 4 (picked `ai-agents-failure-archaeology`, a repo-local skill not shipped in plugin trees); it scored 4 of 4 after on the first run, before the description tune. Owner: the repository owner. Trigger: none set. Rollback is a revert of the fold PR plus `build_all.py`. |

Order. The folds run smallest first, one parent per PR: `observability`, `github`, `retrospective`, `plan`, `research`, `security-review`, `memory`, `technical-writing`, then the `pr` family. Each fold PR states its measured saving and lowers the `src/copilot-cli/skills` ceiling by it, per the ratchet rule in Decision 1. After the folds, one more PR shortens descriptions until `src/copilot-cli/skills` is at or below 15,000 ListingChars, and a RoutingEval gates that PR too. Amendment 2026-12-14, Copilot budget gate, replaces the last step of this plan: the gate reads the `host_budgets` entry, not a `max_listing_chars` of 15,000, and that amendment shortens no description.

Scope limit. The target covers the `src/copilot-cli/skills` listing only. `.claude/skills`, which Copilot CLI also reads inside this repository, gets the same folds through its symlinks and drops to about 22,333 ListingChars by the estimates above. Its 17 repo-local skills keep it over 15,000, so a Copilot CLI session inside this repository still sends some skills by name only. Personal and other plugin skills share the same budget on any machine. This amendment does not decide the `.claude/skills` design point.

## Amendment 2026-12-10, Decision 4 debt record

The owner directed this amendment to keep the fold debt in [Decision 4](#4-record-of-merged-folds-and-shorten-batches). Other sections refer to that record where needed.

## Amendment 2026-12-14, Copilot budget gate

Direction for this amendment came from an orchestrator brief of 2026-12-14 that states owner rulings (rjmurillo). The brief is not readable from the repository, and this record did not check the rulings with the owner. The rulings it states: decide the Copilot budget on evidence, keep the budget state INFERRED, and run no Copilot CLI session.

Problem. The listing ceiling of `src/copilot-cli/skills` was a ratchet that followed the measured value, and the 15,000-char fit count was a report. At `f3bfc57d57` (2026-12-11), the commit before the `pr` family fold, the tree held 70 skills at 16,328 ListingChars and the budget script exited 0 with a ceiling of 16,328. A listing over the design point of Amendment 2026-12-08 raised no red check.

1. **The gate.** A `host_budgets` entry may name `gate_roots`, the trees that host loads as its shipped listing. The `copilot-cli` 15,000 entry names `src/copilot-cli/skills`. For a gated root the budget script exits 1 in three cases: ListingChars is over the entry's `chars`; a skill does not keep a full entry under the name-order fit model; a skill has no parseable description. The script cannot measure a skill of the third kind, so a broken frontmatter block must not make the listing look smaller. The check is `HostGate.passed` in `scripts/skill_description_budget_host.py`. Output keeps the state label: `host budget gate [INFERRED] copilot-cli 15000`.
2. **Ceiling rule.** Two lines hold for a gated root. The gate reads the host budget, so no value in the `roots` block of the budget file can move it. `max_listing_chars` stays the ratchet of Decision 1 and sits under the budget: 14,710 at `e5aa2497f9` (2026-12-14). A `max_listing_chars` above the host budget of a gated root is a config error (exit 2), raised in `scripts/skill_description_budget_config.py`. The ratchet stays because it stops growth inside the spare chars without a reviewed reason. The gate was added because a ratchet raise could pass a listing over the budget. The gate value is the recorded budget of Decision 1, 15,000, the target of spec criterion 3. This amendment did not choose it from the 14,915 to 15,063 range of item 6. This amendment loosens no existing check: the ratchet value did not change.
3. **Config guards.** Only a MEASURED or INFERRED entry may gate. The DISPUTED 30,000 entry reports only, and `gate_roots` on it is a config error. A `gate_roots` name that is not a budget root, and a root that two entries gate, are config errors. `tests/test_skill_description_budget_host.py` pins the live binding in `test_live_config_gates_only_the_copilot_root_at_the_inferred_budget`, because a deleted `gate_roots` deletes the gate. The path filter of `.github/workflows/skill-passive-compliance.yml` now matches `scripts/skill_description_budget*.py` and `tests/test_skill_description_budget*.py`, so a change to the gate code alone runs the CI budget step; `test_ci_path_filter_covers_every_budget_module_and_test` checks it.
4. **Scope.** Before this amendment the budget file tied no root to Copilot CLI: each root got a fit line for each `host_budgets` entry, and only `claude_code_listing.root` tied `src/claude/skills` to Claude Code. The gate covers `src/copilot-cli/skills` alone, the tree that `.github/plugin/marketplace.json` ships as the Copilot CLI plugin. `src/claude/skills` is the Claude Code plugin tree and keeps its own gate (Decision 1); at `e5aa2497f9` (2026-12-14) it is at 15,009 ListingChars. `.claude/skills` is at 20,205 for 82 skills at `e5aa2497f9` (2026-12-14), and 58 of 82 keep a full entry in the model. Copilot CLI also reads it inside this repository, and the scope limit of Amendment 2026-12-08 does not decide its design point. This amendment does not decide it either, so that tree stays reported and not gated.
5. **State and probe.** The Copilot CLI budget stays INFERRED. The author of this amendment states that the work ran no probe of the cap and no Copilot CLI session; this record cites no session record that shows it. A visibility-only probe of the listing cap is an open owner decision. Decision 1 item 7 stands. When a probe reads the cap, a dated amendment to this record states the result and cites the probe artifact, and the same PR changes `chars`, `state`, `source`, and `date` of the entry and the fit model if the probe shows the fill order. `chars` and `state` change only this way. The probe is an owner decision, so no agent starts that change alone, and a new `source` text with no such amendment is not evidence.
6. **Risk.** The gate shows that the plugin's own listing fits a 15,000-char budget under a name-order model. It does not show what Copilot CLI sends. The evidence note `.project-toolkit/analysis/copilot-cli-skill-char-budget-2026-11-28.md` sets the limits of each input. Cap: its line 35 gives the budget in effect as 14,915 to 15,063 chars, with the lower bound VERIFIED and the upper bound INFERRED (2026-11-28). The gate value of 15,000 is above the largest observed full-entry total of 14,915 (2026-11-28), so no observed session shows that a listing of 14,916 to 15,000 chars fits. The ratchet of 14,710 at `e5aa2497f9` (2026-12-14) is the only line under that observed total. Fill order: its line 74 says the full entries were sorted by name in 833 of 2,160 sessions that showed only project skills (2026-11-28), and "The rest were not." Name order is a counting convention, not an observed order. Its line 75 leaves the skip rule open too. Entry cost: its line 59 gives the 93-char cost for an entry whose location is `project`. This record does not show that the cost holds for a plugin entry. Shared budget: personal and other plugin skills share the same budget on any machine (scope limit of Amendment 2026-12-08). For each of these reasons a skill may lose its full entry on Copilot CLI with no red check. The gate can also block a change that the real host would accept, for example a listing of 15,001 to 15,063 chars. A green gate means the listing fits under the recorded model. It is not a measurement, and it is neither sufficient nor necessary for a full entry on Copilot CLI.
7. **The two checks.** Under the name-order, first-miss-stop model the first two checks of item 1 fail together: the last entry fits exactly when the whole listing fits. The script reports both, so a measured fill order can replace the model and leave the char check as it is.
8. **Measured state.** At `e5aa2497f9` (2026-12-14) `src/copilot-cli/skills` holds 64 skills at 14,709 ListingChars, 291 under the budget, and 64 of 64 skills keep a full entry in the model. This change trims no description and runs no RoutingEval, because the tree already fits. `src/claude/skills` holds one more skill, `merge-resolver`, whose entry costs 300 ListingChars at `e5aa2497f9` (2026-12-14). `templates/platforms/copilot-cli.yaml` omits it from the Copilot CLI tree on purpose (`excludeFilenames`, issue #2026). With that entry the Copilot CLI listing would be at 15,009, 9 over.
9. **Check against the pre-fold tree.** The changed script ran against the tree of `f3bfc57d57` (2026-12-11) with the budget file of that commit plus the `gate_roots` binding. With the ceiling of that commit (16,328) it exited 2. With the ceiling at 15,000, and with no ceiling, it exited 1: over by 1,328 chars, 64 of 70 skills with a full entry.
10. **When the gate is red.** Red at the ratchet and under the budget: fold a skill or shorten a description under the Decision 2 rules, or raise `max_listing_chars` with a reviewed reason under the Decision 1 ratchet rule. That rule gives the ratchet to the PR reviewer, who accepts or rejects the reason. The loader refuses a value above the host budget (15,000). A raise above 14,915 gives up the observed margin of item 6, and the reviewed reason must say so. Red at the budget: fold a skill or shorten descriptions in the same PR, under the Decision 2 rules for a removal or a shorten. Do not change `chars`, `state`, or `gate_roots` to pass. `chars` and `state` change only as item 5 states, and a `gate_roots` change is a change to the gate of items 1 and 4. Room is small: an entry with a description near the 200-char cap costs about 300 ListingChars, as the `merge-resolver` entry does, and the tree has 291 spare at `e5aa2497f9` (2026-12-14). The next new Copilot CLI skill needs a fold or a cut in the same PR. The `merge-resolver` exclusion of item 8 is a packaging decision (issue #2026), not a budget rule.

## Amendment 2026-12-17, retire `push-pr`

Richard Murillo chose D20 Option B for #7587 and #7588. Retire `push-pr` after PR #8151 settles. This decision supersedes the 2026-12-08 D2 keep decision for `push-pr` only. Keep `ship` and `validate-pr-description`. Update ADR-064 after #8151 settles.

The `ship` driver already checks the PR body, pushes the reviewed branch and opens or reuses a PR. Commit changes before you run it. The retirement removes the separate command that could skip preflight. It adds no push-only mode. Use `validate-pr-description` for a separate metadata check. See the [removal notice](../../docs/training/install-on-every-host.md#removed-skills).

Richard approved D23 Option A on 2026-12-17. Change the descriptions of `ship` and `github` to distinguish PR publication from GitHub operations. The [RoutingEval](../../evals/reports/push-pr-retire-routing-2026-12-17.md) measured 10 wrong routes in 24 target runs after removal in Round 1. For Round 2 the approved limit was a rise of 0.03 in wrong-route rate for each query set, model and cap. This limit applies only to this retirement.

Round 2 passed. Before removal, 24 of 24 target runs selected `push-pr`. After removal, 24 of 24 selected `ship`. All 16 controls passed in each arm. Separate visibility probes showed the target descriptions at both caps. The Copilot CLI arm remains measurement debt because the harness tests first calls on Claude Code only. The held-out set used the same three requests in both rounds.

At `680237fcaa`, `scripts/skill_description_budget.py` measured 64 entries and 14,709 listing characters in `src/copilot-cli/skills`. The 2026-12-17 build has 63 entries and 14,429 characters. Removing `push-pr` saved 251 characters. The two description edits saved 29 more. The listing leaves 571 under the inferred 15,000 limit. The Hermes delivery pack drops from 399 files to 398. The retired template declared no capability owner.

The new ceilings in `scripts/skill_description_budget.json` equal the measured counts.

| Root | Description characters | Listing characters |
|---|---|---|
| `.claude/skills` | 11,037 | 19,925 |
| `src/claude/skills` | 7,887 | 14,729 |
| `src/copilot-cli/skills` | 7,694 | 14,429 |

## Consequences

### Positive

- One written rule set for removals. Each non-keep entry has an approver, an eval, a checklist, and a notice.
- The 30,000-char Claude Code cap and the 15,000-char Copilot CLI estimate sit in one record with their sources and states.
- The pack and capability-graph effects of a removal are named in one record for each removal after it.

### Negative

- The `world-model-diagnostic` fold ran no Copilot CLI arm and no shown-versus-name-only split. Owner: the repository owner. Trigger: none set (Amendment 2026-12-05).
- The Copilot CLI gate rests on an INFERRED budget and an INFERRED fill model. The real cap or fill order may differ, so a skill may lose its full entry on Copilot CLI with no red check (Amendment 2026-12-14, Copilot budget gate, item 6). History of the target: `src/copilot-cli/skills` was at 25,632 ListingChars, 10,632 over 15,000 (`5523943d45`, 2026-12-01), then at 24,199, 9,199 over (`dd00f7956`, 2026-12-08, Amendment 2026-12-08). At `e5aa2497f9` (2026-12-14) it is at 14,709, which is 291 under.
- The Copilot CLI gate can block a change that the real host would accept, and the 291 spare chars at `e5aa2497f9` (2026-12-14) do not hold one more entry near the description cap (Amendment 2026-12-14, Copilot budget gate, items 6 and 10).
- The 2026-12-08 folds remove 21 skill names from every host (22 before the context row split), Claude Code included, which has room under its own gate. Routing can regress within the 1-in-12 margin per fold, and target `SKILL.md` files grow. Callers that name a folded skill (for example `AGENTS.md`, which names `memory-gate` and `memory-search`) need repair under the removal checklist.
- Keeping `windows-image-updater` and `pipeline-validator` (Amendment 2026-12-04, Azure DevOps) keeps their listing cost in every tree. The 2026-12-01 retire would have freed it. The keep is reversible: a new retire entry with a passing RoutingEval reopens it.

### Neutral

- The Copilot CLI budget stays INFERRED. It gates `src/copilot-cli/skills` only (Amendment 2026-12-14, Copilot budget gate). Codex, Cursor, Muse, and Hermes listing budgets stay out of scope (spec Deferred).
- The `claude_code_listing.source` text in `scripts/skill_description_budget.json` still says "enforce: false" while the field is `true`. This record does not edit that text.

## Impact on Dependent Components

| Component | Impact |
|---|---|
| ADR-115 (proposed amendment, issue #7591) | No effect. The `azure-devops` pack stays, and this record withdraws nothing from the #7591 proposal (Decision 6, Amendment 2026-12-04, Azure DevOps). ADR-115 is not edited. |
| ADR-127 | `pr` is a driver, within 12 KiB, and a gated change (Decision 7). |
| ADR-110 | Ownership moves to `pr` on fold (Decision 7). |
| `templates/platforms/hermes.yaml` | The `azure-devops` pack entry stays (Decision 5, Amendment 2026-12-04, Azure DevOps). |
| `docs/training/install-on-every-host.md` | Holds the removal notices (Decision 2 item 4). |
| `.github/workflows/skill-passive-compliance.yml` | The path filter matches every `scripts/skill_description_budget*.py` module and its tests (Amendment 2026-12-14, Copilot budget gate). |
| `scripts/skill_description_budget.json` | Ceilings lower as cuts merge. The `copilot-cli` 15,000 entry of `host_budgets` names `src/copilot-cli/skills` in `gate_roots` (Amendment 2026-12-14, Copilot budget gate). |

## Implementation Notes

1. Each removal PR cites this ADR, its CutList row, its RoutingEval report, and its release-notes line.
2. Run `uv run python scripts/skill_description_budget.py --budget-file scripts/skill_description_budget.json` before each PR. Lower any ceiling that the cut frees.

## Related Decisions

- ADR-110: capability ownership DAG (Decision 7).
- ADR-115: native plugin support per host. Decision 6 of this record states its effect on the proposed amendment for issue #7591. Accepted ADR-115 is unchanged.
- ADR-127: workflow skills are script drivers (Decision 7).
- ADR-063: cited by `src/claude/skills/memory/SKILL.md`, flagged by PR #7919 as partly reversed. Not amended here.

## References

- `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md` (source of requirements and terms).
- `.project-toolkit/analysis/copilot-cli-skill-char-budget-2026-11-28.md` (PR #7871 evidence note).
- `scripts/skill_description_budget.py`, `scripts/skill_description_budget.json`, `scripts/skill_description_budget_host.py`, `scripts/skill_description_budget_host_config.py`, `scripts/skill_description_budget_config.py`, `scripts/skill_description_budget_measure.py`, `scripts/skill_description_budget_roots.py`.
- `scripts/validation/check_capability_graph.py`, `scripts/validation/check_skill_rewrite_evidence.py`.
- `.github/workflows/skill-passive-compliance.yml`.
- `.project-toolkit/specs/design/DESIGN-007-skill-catalog-prune-m1.md`.
- `evals/reports/fold-debt-routing-2026-12-04.md` (fold-debt RoutingEval, PR #8013) and `evals/reports/ado-skill-retire-routing-2026-12-04.md` (retire RoutingEval, draft PR #8001).
- PRs #7628, #7871, #7913, #7919, #7923, #7935, #7940, #7953, #7954, #7959, #8001, #8013.
