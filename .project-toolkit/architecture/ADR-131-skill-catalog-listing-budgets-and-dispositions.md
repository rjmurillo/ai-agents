---
id: ADR-131
status: accepted
date: 2026-12-04
decision-makers: [rjmurillo]
supersedes: []
superseded-by: null
explainer: null
implemented: false
review-by: 2027-03-01
---
# ADR-131: Skill catalog listing budgets and disposition rules

## Status

Accepted. The owner (rjmurillo) accepted this record and approved the Decision 5 CutList on 2026-12-01, after `adr-review` consensus (architect and critic, 2 rounds). Decision 2 and Decision 4 text changed after those rounds, before the merge as `a7964b6809` (2026-12-03); no agent review round covers that later text. Owner acceptance of this record is the durable approval record for the CutList in Decision 5. The next review is due by 2027-03-01 (`review-by`). Amendment 2026-12-04: the owner reversed the retire of `windows-image-updater` and `pipeline-validator` after its RoutingEval failed. Both skills are keep. Decisions 4 to 7 and the sections after them state the current record; the Amendment 2026-12-04 section states the change and its evidence.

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

The Copilot CLI budget of 15,000 chars is a target under spec criterion 3. The budget script reports it and does not gate it, because the value is INFERRED.

| Host | Budget | State | Source |
|---|---|---|---|
| Claude Code 2.1.332 | 30,000 listing chars (`listing_cap_chars`) | MEASURED, 2026-11-29, gated | `claude_code_listing.source` in `scripts/skill_description_budget.json`: one headless session against `src/claude` at `bba8f68c3c`, isolated HOME, no other plugin, default cap, read from the `skill_listing` attachment. Two readings gave 29,983 and 29,951 chars. |
| Copilot CLI | 15,000 chars | INFERRED, 2026-11-28, reported not gated | `host_budgets` in the same file: largest observed full-entry total 14,915 chars across 9,390 local sessions, Copilot CLI 1.0.32 to 1.0.116 (PR #7871 evidence note). |
| Copilot CLI | 30,000 chars | DISPUTED, 2026-11-28, reported not gated | Same file: upstream source 2 says 30,000, source 1 says 15,000. |

Rules that follow from the table:

1. The Claude Code gate enforces a margin of 3,000 chars (`margin_chars`). A root may use `listing_cap_chars` minus `other_listing_chars` (6,137) minus `margin_chars`, which is 20,863 chars. `enforce` is `true` in the budget file. At `5523943d45` (2026-12-01) `src/claude/skills` needs 19,308 chars, which leaves 1,555 spare. These figures are for `src/claude/skills`, the only tree the Claude Code gate checks.
2. The measurement ran with an isolated HOME and no other plugin. Only the 3,000-char margin covers other plugins and built-in growth.
3. The Claude Code entry cost is `entry_overhead_chars` (21) plus name plus description. The value 21 holds for the plugin name `project-toolkit` only.
4. The Copilot CLI entry cost of 93 chars is `COPILOT_ENTRY_MARKUP_CHARS` (`scripts/skill_description_budget.py:87`).
5. The description cap is 200 chars (`description_cap.max_chars`). At `5523943d45` (2026-12-01), `src/claude/skills` and `src/copilot-cli/skills` have 0 over-cap descriptions. `.claude/skills` has 14 grandfathered over-cap descriptions, all `ai-agents-*` skills. Whether those skills stay in the dogfood listing (spec open question 2) is not decided here.
6. The Claude Code measurement does not record the context window of its session. Spec open question 1 (design-point window) stays open. This record does not answer it.
7. The Copilot CLI budget stays INFERRED until a probe reads the cap directly. The spec asks to re-run the PR #7871 probe on each Copilot CLI version bump.

The gate is `scripts/skill_description_budget.py`. It reads `scripts/skill_description_budget.json`, prints ListingChars and fit counts per tree and host, and exits non-zero when a tree is over its ceiling. CI runs it in `.github/workflows/skill-passive-compliance.yml` (step "Run skill description budget" at line 99, command at line 100, at `5523943d45`). The pre-PR gate is "Skill Description Budget" (`scripts/validation/pre_pr_sequence.py:571`).

Ratchet rule (from the budget file): lower a ceiling in the same PR as each cut. Raise one only with a reviewed reason. No gate enforces tightening. The script has only the manual `--tighten` flag (`scripts/skill_description_budget.py:277`), so the PR reviewer owns the ratchet.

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
   - The spec leaves the admitting margin to the owner at plan registration (open question 4), so this record sets no number.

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

That file has no heading named "Removed skills" at `5523943d45` (2026-12-01). Its closest text is a "Retired folders:" paragraph at line 391. The first removal PR after acceptance of this record adds a `## Removed skills` heading to the file and puts each notice line under it.

A removal that changes a Hermes pack follows ADR-115 Decision 6: `templates/platforms/hermes.yaml` maps each shipped skill to one pack.

### 3. Fold order and fold plan

The owner directed that folds merge one parent per PR, so a later eval change traces to one fold without a bisect (PR #7913 and PR #7919 bodies). This record keeps that rule.

PR #7913 cites "the 18-skill merge plan" and PR #7919 cites "Fold 2 of 11". Neither list is in the tree: a search of `.project-toolkit/` and `docs/` at `5523943d45` (2026-12-01) for "18-skill" and "of 11" finds neither list. The Decision 5 CutList is the current plan of record.

### 4. Record of merged folds and shorten batches

This record notes five merged folds as owner-directed merge-into Dispositions. No owner direction authorizes accepting their evidence gaps as exceptions. The folds predate this record. Spec line 135 says no Disposition other than keep merges without a passing RoutingEval, so the gaps below are debt. Dates are ISO merge dates from `git log` on `origin/main` at `5523943d45` (2026-12-01); the evidence columns come from each PR body.

| PR | Merge commit | Merged | Folded skills | Target | Before and after arm | Default-cap arm (criterion 6) | Cost fields (criterion 10) | Gate result in the body | Notice in `install-on-every-host.md` |
|---|---|---|---|---|---|---|---|---|---|
| #7913 | `7e52b8e54d` | 2026-11-29 | `analysis-provenance` | `evidence-provenance` | Yes: targeted 14 of 14 correct in each arm; description cuts 76 of 76; neighbor controls 24 of 24. Per-skill gate G4 passed. G1 to G3 over 340 queries not run. | No (`--char-budget 80000`) | Models and query counts yes; token totals and wall time no | `build_all.py --check` exit 0; budget gate exit 0; `pre_pr.py` exit 0, FAIL 0, BLOCKED 0 | No line |
| #7919 | `0b1f6c952b` | 2026-11-30 | `memory-consolidate`, `memory-enhancement`, `curating-memories`, `memory-documentary` | `memory` | Yes: per-skill table, G4 pass for every skill | No (`--char-budget 80000`) | Models yes; token totals and wall time no | `build_all.py --check` exit 0; budget gate exit 0; `pre_pr.py` exit 0, FAIL 0, BLOCKED 0 | No line (edited `memory-and-learning.md`) |
| #7953 | `fb8c4a775f` | 2026-12-01 | `pr-quality`, `security-detection`, `taste-lints`, `golden-principles` | `review` | No (one new autoplan route scenario, R18) | No | None | `build_all.py --check` exit 0; budget gate exit 0; `pre_pr.py` exit 0 with 3 advisory findings | No line for the four children; file edited |
| #7954 | `b9404c3426` | 2026-12-01 | `style-enforcement`, `validation-authority` | `test` | No | No | None | `build_all.py --check` exit 0; budget gate exit 0; `pre_pr.py` exit 0 | Yes, by name (Muse section only) |
| #7959 | `5523943d45` | 2026-12-01 | `pr-review` | `pr-comment-responder` | No (three routing queries and two autoplan route cases retargeted) | No | None | `build_all.py --check`, budget gate, and `pre_pr.py` exit 0 | Yes, by name (Muse section only) |

That is 12 folded skills in 5 PRs at `5523943d45` (2026-12-01). 0 of 5 folds ran a RoutingEval at the host default cap. 2 of 5 folds (#7913, #7919) ran a before and after arm at a lifted cap, and 3 of 5 ran none. 9 of the 12 folded skills have no mention in `docs/training/install-on-every-host.md` at `5523943d45` (2026-12-01): `analysis-provenance`, `memory-consolidate`, `memory-enhancement`, `curating-memories`, `memory-documentary`, `pr-quality`, `security-detection`, `taste-lints`, and `golden-principles`. `docs/training/migrate-v0-6-to-v0-7.md` names `pr-quality`, so 8 of the 12 have no notice line in either file.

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

Debt, as recorded at acceptance on 2026-12-01 (the current state is in "Debt state at Amendment 2026-12-04" below). One owner, the repository owner, and one trigger: the first removal PR after acceptance of this record pays the debt. That PR's checklist names it. The PR runs one RoutingEval over queries aimed at all 12 folded skills, with a before and after arm and a default-cap arm. The base of that PR already holds all 12 folds, so the before arm runs at `7e52b8e54d^` (`fa2695d6d2`, 2026-11-29), the first parent of the first fold merge (#7913). All 12 folded skills have a `SKILL.md` in `src/claude/skills` at that commit. That ref also predates the three shorten batches (#7923, #7935, #7940), so a before and after difference mixes fold effects with description cuts. No cleaner ref exists, because every shorten batch merged after the first fold. The report states this confound. The after arm runs at the PR head. The pass condition is the Decision 2 item 2 merge-into condition: queries aimed at each folded skill reach its surviving owner at no worse than the before arm minus the registered margin, at both caps. The report names both refs and the result per folded skill. The debt clears only on a passing result. No new gate enforces this.

Debt state at Amendment 2026-12-04:

- RoutingEval debt: cleared on 2026-12-04. The retire PR (draft PR #8001) ran this RoutingEval and failed it at the 80000 cap (the run files of that first fold-debt run are not committed; the PR #8013 report records the result): `review` lost routes for `security-detection` and `taste-lints`, and `test` lost routes for `style-enforcement` and `validation-authority`. PR #8013 (`d536ad6c49`, 2026-12-04) changed the `review` and `test` descriptions and reran it with the refs above. At the 80000 cap, with 3 runs per query, each folded skill reaches its owner on as many runs as before on `claude-sonnet-5-5` and `claude-opus-5-5` (93 of 99 before and after on each model). At the default cap, with 1 run per query, no folded skill scores lower than before on either model; the totals rose from 22 to 30 of 33 on Sonnet and from 24 to 31 of 33 on Opus. Report: `evals/reports/fold-debt-routing-2026-12-04.md`. The report does not split results by skills shown with a description and skills shown by name only (REQ-5); the pass condition above does not need that split. PR #8013 is not a removal PR; it pays only this part of the debt.
- Notice-line debt: open. 9 of the 12 folded skills still have no line in `docs/training/install-on-every-host.md` (2026-12-04). The first removal PR after acceptance of this record adds them.

### 5. CutList and keep decisions as of 2026-12-01

The owner approved these entries on 2026-12-01 in four decision briefs (D1 to D4) of an owner work session. That session is not readable from the repository. Owner acceptance of this record is the durable approval record. This record is the one CutList of record. Amendments to it carry a date. The two rows for `windows-image-updater` and `pipeline-validator` changed by Amendment 2026-12-04.

| Skill or family | Disposition | Replacement | Admitting RoutingEval | Status |
|---|---|---|---|---|
| `windows-image-updater` | keep (Amendment 2026-12-04; was retire, approved 2026-12-01) | not applicable | not applicable. The retire RoutingEval failed: `evals/reports/ado-skill-retire-routing-2026-12-04.md` | Approved 2026-12-04. The owner chose keep after the retire failed its RoutingEval. |
| `pipeline-validator` | keep (Amendment 2026-12-04; was retire, approved 2026-12-01) | not applicable | not applicable. The retire RoutingEval failed: `evals/reports/ado-skill-retire-routing-2026-12-04.md` | Approved 2026-12-04. The owner chose keep after the retire failed its RoutingEval. |
| `pr-comment-responder`, `pr-babysit`, `maintainer-review`, `reviewer-findings`, `takeover`, `modernize` | merge-into(`pr`, a new target) | `pr` | None | Approved in direction, not admitted. No removal in this family merges until a RoutingEval passes. |
| `pr-autofix` | keep, as the many-PR skill | not applicable | not applicable | Approved in direction. |
| `negotiation`, `business-strategy`, `work-operating-model`, `world-model-diagnostic`, `slo-designer`, `chaos-experiment` | keep | not applicable | not applicable | Approved. The owner chose to keep these six niche skills. |

Details:

1. **Keep `windows-image-updater` and `pipeline-validator` (Amendment 2026-12-04).** PR #7628 (`08c7906db2`, 2026-11-26) moved both into the Hermes pack `azure-devops`. Their only Hermes pack is `src/hermes/project-toolkit-azure-devops/`, which holds exactly these two skills. The pack entry is the `azure-devops` key in `templates/platforms/hermes.yaml` (2026-12-04). On 2026-12-01 the owner approved retire, with "none" as the replacement. Usage evidence for the two skills is not recorded in this record. The retire RoutingEval in draft PR #8001 failed every cell: after the removal, queries aimed at the two skills went to a wrong skill on 5 of 12 runs (`claude-sonnet-5-5`) and 8 of 12 runs (`claude-opus-5-5`), at the default cap and at the 80000 cap, against 0 of 12 before. The wrong routes went to `pr-babysit`, a pull request watcher with no pipeline validation or image update steps, and to `autoplan` and `analyze`. PR #8001 closed without merge on 2026-12-04. On 2026-12-04 the owner chose keep. Both skills, their mirrors, and the `azure-devops` pack stay. No other alternative is recorded: a neighbor-description edit, as PR #8013 used for the fold debt, was not tried for this retire.
2. **PR workflow family.** The family becomes two skills. `pr` handles one PR. `pr-autofix` handles many PRs. `pr-review` already folded into `pr-comment-responder` in #7959. The skill `pr` does not exist in `src/claude/skills` at `5523943d45` (2026-12-01), so the fold creates it. `pr-autofix` exists there.
3. **Six niche skills.** The owner chose keep. Each stays in the catalog at its current listing cost.

### 6. Effect on the proposed ADR-115 amendment (issue #7591)

ADR-115 line 31 states a proposed amendment of 2026-11-25 for issue #7591, "not in force". Issue #7591 is open at 2026-12-01 ("task(hermes): decide delivery pack capacity and Azure DevOps migration"). The proposed layout names an `azure-devops` pack at ADR-115 line 128. Lines 137, 138, 140, 207, and 209 also name it. The pack is not an accepted part of ADR-115. It ships in `templates/platforms/hermes.yaml:80-82` since #7628. #7628 added the `azure-devops` pack before the owner ruled on #7591; ADR-115 line 31 still states the four-pack table.

Amendment 2026-12-04: Decision 5 keeps both skills, so the `azure-devops` pack stays in `templates/platforms/hermes.yaml` and this record withdraws nothing from the #7591 proposal. Whether the pack is part of ADR-115 is the #7591 question, and the owner rules on it. This record does not amend accepted ADR-115, and it does not edit ADR-115. Hermes users who installed the pack take no step.

### 7. Interaction with ADR-127 and ADR-110

**ADR-127 (workflow skills are script drivers).** ADR-127 Decision 1 requires a skill to be a `driver` when its instructions tell the model to run a push, a merge, a branch delete, a history rewrite, or a write to an external service. It names creating or editing a PR, an issue, or a comment as a write to an external service. ADR-127 Decision 2 limits a driver `SKILL.md` to 12 KiB and puts detail in `references/`. Decisions 2 to 6 and 8 bind driver skills.

- The `pr` `SKILL.md` MUST be at most 12 KiB. The six source `SKILL.md` files total 98,191 bytes at `5523943d45` (2026-12-01) (`pr-comment-responder` 22,878; `pr-babysit` 14,096; `maintainer-review` 13,276; `reviewer-findings` 23,634; `takeover` 7,143; `modernize` 17,164). The fold therefore moves most text into `references/`.
- INFERRED: `pr` falls under Decision 1, because the family comments on and acts on PRs. This record did not read each source skill against Decision 1.
- A fold is a gated change under ADR-127 Decision 7: it moves sections into `references/`.
- A new skill that lands beside a deleted one may be a rename, so it is gated. ADR-127 Decision 7 and ADR-057 line 340 name the old runner's `--renamed-from` (`scripts/eval/eval-prompt-change.py`) for that eval. That runner contract is superseded for skills (see the amendment item below). The receipt contract anchors the comparison on a baseline pass of the unchanged skill at the base commit (ADR-057 line 427), and it states no procedure for a new skill with predecessors.
- The check computes the baseline tree hash from the new skill directory at the merge base (`scripts/validation/check_skill_rewrite_evidence.py:224`). It refuses a pass set with no baseline that holds that tree (`scripts/validation/skill_rewrite_receipt.py:264-265`). For `pr` the directory does not exist at the merge base, so the check has no baseline shape for six predecessors. The `pr` fold PR owns this gap: it changes the check to accept a predecessor baseline, or it reports the check result as failed with the reason. This record does not change the check. The PR body names the six predecessors and both refs. The check (`scripts/validation/check_skill_rewrite_evidence.py`) does not verify the predecessor name. A reviewer reads it from the PR body. A rewrite split into a delete PR and a later add PR is not detected. A reviewer owns that case. Any deletion in the PR gates every new skill in it.
- The ADR-127 gated-change eval and the RoutingEval are two artifacts. The RoutingEval is the description-routing harness (`evals/skill-description-routing/route_cli.py` and `score.py`, from the fold PR bodies). The ADR-127 evidence is a frozen case tree `evals/skills/<name>/` plus per-pass skillopt receipts (`receipt.json` schema 2 and `aggregate-result.json`) under `evals/skill-rewrites/<name>/<pass>/`, whose floors the check recomputes (`scripts/validation/check_skill_rewrite_evidence.py:40-51`). The `pr` fold needs both.
- Whether the ADR-127 check ran on the five fold PRs: it sits in the pre-PR sequence (`scripts/validation/pre_pr_sequence.py:586`, "Skill Rewrite Evidence (ADR-127)"). Each of the five bodies reports `pre_pr.py` exit 0. None names this gate or a results file. That it ran is INFERRED from the exit codes.
- ADR-127 Amendment 2026-11-28 supersedes in part Decisions 7 and 9 (runner command, scenario location, results file, identity block) when ADR-057's PR C1 merges. C1 merged as #7891 (`e1e9b557f8`, 2026-11-28), so the amendment is in effect.
- ADR-127 does not set a catalog size or a listing budget. This record owns those.

**ADR-110 (capability ownership DAG).** ADR-110 Decision 4 lists six invariants a gate may refuse: one canonical owner per capability name, every `depends-on` name resolves to some `owns` entry, no node depends on a capability it owns, an acyclic edge set, no projection owns an unowned capability, and a deprecated node requires `replaced-by`. Decision 5 says a file with no `capability` block is not a node.

1. At `5523943d45` (2026-12-01) `pr-comment-responder` declares `owns: [review-conversation, review-thread-closure]`, and `pr-babysit` declares `depends-on` for both. When both fold into `pr`, `pr` takes the `owns` entries, and the `depends-on` lines inside the folded set are removed. Otherwise invariant 1, 2, or 3 fails.
2. `pipeline-validator` declares `depends-on: untrusted-content-handling` and owns nothing. Decision 5 keeps it (Amendment 2026-12-04), so its node stays. A retire of a node like it removes the node and leaves no unresolved edge in the owner direction.
3. The gate is `scripts/validation/check_capability_graph.py`. `STATUSES` is `active`, `sunset`, `deprecated`, `retired` (line 120). A node with status `sunset` or `deprecated` needs `replaced-by`, or both `replacement-platform` and `replacement-owner` (lines 260 to 264). Status `retired` has no such rule. A retire with replacement "none" therefore deletes the node with its `SKILL.md`, or sets `status: retired`.

## Prior Art Investigation

### What Currently Exists

- `scripts/skill_description_budget.py` and `.json` hold the ratchet, the Claude Code budget, and the host budgets.
- DESIGN-007 (catalog prune M1) and DESIGN-018 (M2) hold the removal checklist the spec reuses.
- Five merged folds and three merged shorten batches (Decision 4).

### Historical Rationale

Epic #1944 (Skill Catalog Triage, closed) deleted skills through design documents. The spec of 2026-11-28 keeps that shape and adds host budgets and evals. The owner directed on 2026-11-28 to shrink the number of skills and the descriptions of the surviving skills, and to spend tokens on evals to keep the catalog usable (spec, "Direction of record").

### Why Change Now

Five folds merged without this record. On 2026-12-01, 8 more skills are on the CutList of Decision 5 (2 retire, 6 merge-into). Amendment 2026-12-04 changed the 2 retire rows to keep. Each further removal changes plugin consumers. The spec requires this ADR before the first removal merges.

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

## Consequences

### Positive

- One written rule set for removals. Each non-keep entry has an approver, an eval, a checklist, and a notice.
- The 30,000-char Claude Code cap and the 15,000-char Copilot CLI estimate sit in one record with their sources and states.
- The pack and capability-graph effects of a removal are named before the first removal merges.

### Negative

- 3 of 5 recorded folds ran no RoutingEval, and the other 2 ran none at the default cap (Decision 4, `5523943d45`, 2026-12-01). PR #8013 cleared that RoutingEval debt on 2026-12-04 (Decision 4).
- 9 of 12 folded skills have no notice line in `docs/training/install-on-every-host.md` (2026-12-04). The first removal PR after acceptance of this record adds the missing lines.
- `src/copilot-cli/skills` is at 25,632 ListingChars against a 15,000-char target, 10,632 over (`5523943d45`, 2026-12-01). The Copilot CLI target is not met.
- Keeping `windows-image-updater` and `pipeline-validator` (Amendment 2026-12-04) keeps their listing cost in every tree. The 2026-12-01 retire would have freed it. The keep is reversible: a new retire entry with a passing RoutingEval reopens it.

### Neutral

- The Copilot CLI budget stays INFERRED and ungated. Codex, Cursor, Muse, and Hermes listing budgets stay out of scope (spec Deferred).
- The `claude_code_listing.source` text in `scripts/skill_description_budget.json` still says "enforce: false" while the field is `true`. This record does not edit that text.

## Impact on Dependent Components

| Component | Impact |
|---|---|
| ADR-115 (proposed amendment, issue #7591) | No effect. The `azure-devops` pack stays, and this record withdraws nothing from the #7591 proposal (Decision 6, Amendment 2026-12-04). ADR-115 is not edited. |
| ADR-127 | `pr` is a driver, within 12 KiB, and a gated change (Decision 7). |
| ADR-110 | Ownership moves to `pr` on fold (Decision 7). |
| `templates/platforms/hermes.yaml` | The `azure-devops` pack entry stays (Decision 5, Amendment 2026-12-04). |
| `docs/training/install-on-every-host.md` | Gets a `## Removed skills` heading and the missing notice lines in the first removal PR after acceptance of this record (Decision 2). |
| `scripts/skill_description_budget.json` | Ceilings lower as cuts merge. |

## Implementation Notes

1. Each removal PR cites this ADR, its CutList row, its RoutingEval report, and its release-notes line.
2. The first removal PR after acceptance of this record pays the notice-line debt in Decision 4 and names it in its checklist.
3. Run `uv run python scripts/skill_description_budget.py --budget-file scripts/skill_description_budget.json` before each PR. Lower any ceiling that the cut frees.

## Amendment 2026-12-04: keep the two Azure DevOps skills

Owner decision of 2026-12-04 (rjmurillo): keep `windows-image-updater` and `pipeline-validator`. This reverses the retire the owner approved on 2026-12-01.

Evidence. The retire RoutingEval (Decision 2 item 2) ran in draft PR #8001. Before arm: the catalog at `8ccc4a30f8` (2026-12-03). After arm: the same catalog without the two skills. 4 queries, 3 runs each, at the default cap and at the 80000 cap. The rule allows a wrong-route delta of at most the harness margin, +0.03. Observed: +0.417 on `claude-sonnet-5-5` and +0.667 on `claude-opus-5-5`, at both caps. Every cell failed. Report: `evals/reports/ado-skill-retire-routing-2026-12-04.md`. PR #8001 closed without merge on 2026-12-04.

Changes in this record:

- Decision 5: the two CutList rows are keep. Detail 1 states the reversal.
- Decision 6: the `azure-devops` Hermes pack stays, and the #7591 proposal is unchanged by this record.
- Decision 4: the RoutingEval debt cleared through PR #8013 on 2026-12-04. The notice-line debt stays with the first removal PR after acceptance of this record.
- Decision 2, notice-location paragraph: "the retire PR" now names the first removal PR after acceptance of this record. The rule does not change.
- Decision 7, Prior Art, Consequences, Impact, and Implementation Notes: statements about the retire PR now name the first removal PR, or state the keep.

The rules of Decisions 1 to 3 and the other CutList rows do not change.

## Related Decisions

- ADR-110: capability ownership DAG (Decision 7).
- ADR-115: native plugin support per host. Decision 6 of this record states its effect on the proposed amendment for issue #7591. Accepted ADR-115 is unchanged.
- ADR-127: workflow skills are script drivers (Decision 7).
- ADR-063: cited by `src/claude/skills/memory/SKILL.md`, flagged by PR #7919 as partly reversed. Not amended here.

## References

- `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md` (source of requirements and terms).
- `.project-toolkit/analysis/copilot-cli-skill-char-budget-2026-11-28.md` (PR #7871 evidence note).
- `scripts/skill_description_budget.py`, `scripts/skill_description_budget.json`.
- `scripts/validation/check_capability_graph.py`, `scripts/validation/check_skill_rewrite_evidence.py`.
- `.github/workflows/skill-passive-compliance.yml`.
- `.project-toolkit/specs/design/DESIGN-007-skill-catalog-prune-m1.md`.
- `evals/reports/fold-debt-routing-2026-12-04.md` (fold-debt RoutingEval, PR #8013).
- `evals/reports/ado-skill-retire-routing-2026-12-04.md` (retire RoutingEval, draft PR #8001).
- PRs #7628, #7871, #7913, #7919, #7923, #7935, #7940, #7953, #7954, #7959, #8001, #8013.
