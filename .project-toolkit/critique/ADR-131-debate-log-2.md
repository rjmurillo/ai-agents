# ADR Debate Log 2: ADR-131 Amendment 2026-12-04 and Owner Acceptance

## Summary

- **ADR**: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`
- **Rounds**: 2 of 10
- **Outcome**: Consensus (architect Accept, critic Accept)
- **Final Status**: accepted. The owner (rjmurillo) accepted the record and its Decision 5 CutList on 2026-12-01. The panel did not set the status; it reviewed the text that records it.
- **Panel**: reduced panel, architect and critic, plus one refuting seat (analyst) on the claims ledger. The edit changes no executable enforcement, and no script, test, build file, or workflow reads ADR-131 (`grep -rln "ADR-131" scripts tests build .github`, no match, 2026-12-04).
- **Prior debate log**: `.project-toolkit/critique/ADR-131-debate-log.md`, closed.
- **Claims ledger**: `.project-toolkit/critique/ADR-131-amendment-2026-12-04-claims-ledger.md`

## Owner Direction

- 2026-12-01: the owner accepted ADR-131 and approved the Decision 5 CutList.
- 2026-12-04: the owner decided to keep `windows-image-updater` and `pipeline-validator`, after the retire RoutingEval in draft PR #8001 failed. Owner rule: an ADR always reads as the current source of truth, so the reversal is recorded inside ADR-131 as a dated amendment.

## Edit Scope

- Frontmatter: `status` to `accepted`, `date` to 2026-12-04 (last updated), `review-by` to 2027-03-01.
- Status section: acceptance record and a pointer to Amendment 2026-12-04.
- Decision 5: the two CutList rows are keep; Detail 1 states the reversal and the eval result.
- Decision 6: the `azure-devops` Hermes pack stays; no ruling on issue #7591.
- Decision 4: debt state at the amendment. RoutingEval debt cleared through PR #8013 (`d536ad6c49`, 2026-12-04); notice-line debt open.
- Decision 2 notice-location paragraph, Decision 7 item 2, Prior Art, Consequences, Impact, Implementation Notes: retire-PR statements now name the first removal PR or state the keep.
- New section: Amendment 2026-12-04.
- Evidence: new `evals/reports/ado-skill-retire-routing-2026-12-04.md` with its 4 run files; per-skill default-cap table and 80000-cap denominators added to `evals/reports/fold-debt-routing-2026-12-04.md`.

## Round 1 Summary

### Key Issues Addressed

- P0 (architect, critic): the Impact row for ADR-115 still said the pack leaves the #7591 proposal, against amended Decision 6. Fixed: "No effect".
- P1 (architect): the Decision 4 "Debt." paragraph read as a current instruction to rerun the RoutingEval. Fixed: it now reads as recorded at acceptance and points to the debt state below it.
- P1 (critic): the Changes list said Decisions 1 to 3 do not change, but the Decision 2 notice-location wording changed. Fixed: Decision 2 is listed; the closing line says the rules of Decisions 1 to 3 do not change.
- P2 applied: before-and-after totals wording; line 214 amendment clause; first-run provenance note; REQ-5 gap note; 80000-cap denominators in the fold report.
- P2 not applied: renaming the Decision 5 heading (kept stable for anchors; a dated note under the heading names the changed rows) and the README summary date (generated file; `date` means last updated in the ADR template). The critic accepted both in round 2.
- Refuting seat: no ledger row refuted. It confirmed the jsonl recounts (retire and fold default cap) and noted that the `outcome` field in fold after-arm rows is scored against the folded skill, so counts use `first` against the owner, as the report does.
- Gate escape: the ledger self-consistency gate recorded VERIFIED before round 1 and missed the Impact row. Recorded in the ledger.

### Agent Positions

| Agent | Round 1 | Round 2 |
|-------|---------|---------|
| architect | Block (P0 Impact row, P1 debt paragraph) | Accept. All fixes in place. |
| critic | Block (P0 Impact row, P1 Decision 2 change list). Recomputed every count from the jsonl; all match. | Accept. The two unapplied P2s are acceptable. |
| analyst (refuting seat) | No factual finding. | Not rerun; no claim changed. |

## Decision

Both seats accept the amendment as edited. ADR-131 records the owner acceptance of 2026-12-01 and the keep decision of 2026-12-04 for `windows-image-updater` and `pipeline-validator`.

## Follow-up Edit: Citations

Edits after round 2, from pre-PR gates and `/review` findings. No rule or table changed, and no seat re-ran; `/review` reviewed the final text.

- `memory/SKILL.md` becomes `src/claude/skills/memory/SKILL.md`, the tracked path, in Decision 4 and Related Decisions. The ADR Lifecycle Frontmatter `cited-paths-exist` check flagged the short path.
- Decision 5 Detail 1: the `templates/platforms/hermes.yaml` citation names the `azure-devops` key, not a line range. Citation Freshness reads anchors from the whole Markdown line, and later skill names on that line sit outside lines 80-82.
- The two Status paragraphs join into one, with no word changed, to keep the record at 300 lines or fewer (taste-lints `file-size` warns above 300).
- Decision 4: the note on uncommitted run files names the first fold-debt run, because the retire run files are committed (spec-compliance axis, /review round 1).
- Decision 5 Detail 1 records that no other alternative is recorded and that a neighbor-description edit was not tried; Consequences states the keep is reversible (decision-rigor axis, /review round 1).

## Merge Resolution: origin/main `9fb483dff6` (2026-12-05)

The branch merged `origin/main` after #8021 fixed the devops byte ceiling. ADR-131 and its index conflicted with #8012 and #8015. The marker `babbbf8747` no longer covers the head; a new `/review` runs at the merge head.

- Frontmatter: `status: accepted` (owner decision 2026-12-01), `date: 2026-12-05`.
- Decision 5 Details: item 1 from this branch; items 2 and 3 from main.
- The two 2026-12-04 amendments carry subject labels: "Amendment 2026-12-04, world-model-diagnostic" and "Amendment 2026-12-04, Azure DevOps". Main's stale sentence "Owner acceptance of the whole record is still pending" now points to the Status section, and the sentence before it moves to the past tense ("edited", "left"). Three "Amended 2026-12-04:" notes in main's Decision 5 rows and details now read "Amendment 2026-12-04, world-model-diagnostic:". No other edit to main's amendment text.
- Notice-line trigger: the branch text said "the first removal PR after acceptance" pays the debt. Removal PRs #7966, #8000, and #8012 merged after acceptance and did not, so that text was false. Decision 2, Decision 4, Consequences, Impact, and Implementation Notes now state that no trigger is set. The record sets no new trigger; that is an owner decision.
- Margin: main registers a margin for `world-model-diagnostic` only. The retire text and both eval reports say no margin is registered for their Disposition and that the harness margin applied.
- Line budget: the Azure DevOps amendment section is one paragraph; the Decision 4 current-state text joins the as-recorded paragraph; two Consequences bullets are joined. The file stays at 300 lines (taste-lints `file-size`). The Decision 6 paragraphs stay separate: a joined line puts `azure-devops` beside the ADR-115 line 31 citation and fails Citation Freshness.
- Claims ledger rows 23 to 28 cover the new claims.

### Merge Round

| Seat | Vote | P0 | P1 | Resolution |
|---|---|---|---|---|
| architect | Disagree-and-Commit | 0 | 1 | Positive consequence "named before the first removal merges" was false (#7963 and #7966 merged before #7961). Fixed: "named in one record for each removal after it". |
| critic | Accept | 0 | 1 | Retire report line 3 cited the ambiguous "Amendment 2026-12-04". Fixed: "Amendment 2026-12-04, Azure DevOps". |

P2 items applied: the amendment states why the notice-line debt has no trigger; the retire also fails at zero margin and at 1 in 12; Status notes that Amendment 2026-12-05 changed Decision 2 item 2 and names the acceptance source as an owner decision not readable from the repository; the fold-debt clear states it passes at zero margin and has no Copilot CLI arm; Decision 2 cites `9fb483dff6` for the missing heading; the Impact row drops the heading requirement; the Azure DevOps amendment moves before Amendment 2026-12-05.

P2 items not applied, flagged for the owner: "1 query run in 12 (about 10%)" is 8.3% (main's Decision 2 item 2 and Amendment 2026-12-05 text, which this PR does not edit).

Consensus: reached (1 Accept, 1 Disagree-and-Commit, no Block).

