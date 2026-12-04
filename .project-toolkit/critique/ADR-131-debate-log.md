# ADR Debate Log: ADR-131 Skill Catalog Listing Budgets and Disposition Rules

## Summary

- **ADR**: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`
- **Rounds**: 2 of 10
- **Prior debate log**: none
- **Panel**: architect and critic. ADR-131 records rules and past work. It changes no executable gate and no rule file that another gate reads, so the AGENTS.md trigger selects the reduced panel.
- **Outcome**: Consensus (architect Disagree-and-Commit, critic Disagree-and-Commit)
- **Final Status**: proposed. The record names owner acceptance as the durable approval of its CutList, so the status stays `proposed` until the owner accepts it.

## Round 1 Summary

Both agents reviewed the draft independently at `5523943d45` (2026-12-01). Both voted Block.

### Key Issues Addressed

- P0 (architect, critic): Decision 4 said PR #7913 had no before and after eval arm. The #7913 body reports three arms (targeted 14 of 14 in each arm, description cuts 76 of 76, neighbor controls 24 of 24).
- P0 (critic): Decision 4 ratified five merged folds as exceptions with no owner direction to cite. 0 of 5 folds ran at the host default cap (spec criterion 6). 9 of 12 folded skills have no notice in `docs/training/install-on-every-host.md` (REQ-9).
- P0 (architect): Decision 6 claimed to amend ADR-115 Decision 6. ADR-115 line 128 sits inside a proposed amendment that is not in force (ADR-115 line 31; issue #7591 open on 2026-12-01).
- P1: shorten batches #7923, #7935 and #7940 merged with no record; Decision 1 MUST was ambiguous for the inferred Copilot CLI budget; the retire rule for the ADR-110 capability graph was inferred, not checked; the 12 KiB limit for a new `pr` skill was a claim, not a MUST; ADR-127 Decision 7 (gated changes, rename case) was missing; the owner approval had no cited source; the CutList had no admitting-eval column; merge-into a new target was undefined; the eval debt had two triggers and no owner.
- P2: eight citation and wording corrections (entry-cost constant, workflow line, tree scope of the Claude Code figures, `security-detection` now in `review`, CutList title, the #7628 Hermes move, the #7954 pack change, spec open question 2, measurement conditions, ratchet owner, issue references).

### Major Changes Made

- Decision 4 became a per-fold table that records each fold's evidence and gaps. "Ratify" became "record". The gaps are listed as debt with one trigger (the retire PR) and one owner (the repository owner).
- Decision 6 became "Effect on the proposed ADR-115 amendment (issue #7591)". ADR-115 is not edited.
- Decision 1 binds the MUST to the gated Claude Code budget on `src/claude/skills`. Copilot CLI 15,000 is a reported target, 10,632 chars over at `5523943d45`.
- Decision 2 scopes the removal checks to merge-into, move-to-pack and retire, defines the retire pass condition, and allows merge-into a new target with a stated baseline.
- Decision 5 gained an "Admitting RoutingEval" column. Its rows read "approved, not admitted".
- Decision 7 states the `pr` 12 KiB limit as a MUST (six source bodies total 98,191 bytes), adds ADR-127 Decision 7, and replaces the inferred capability-graph rule with `check_capability_graph.py:120` and `:260-264`.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Block (P0: Decision 6 amends a line not in force; P0: #7913 eval claim false) |
| critic | Block (P0: fold evidence wrong and REQ-9 skipped; exceptions without owner direction) |

## Round 2 Summary

Both agents re-read the revised ADR and checked each round 1 finding. All 18 architect findings and all 14 critic findings are resolved.

### Key Issues Addressed

- Critic N1 (P1): the #7935 row said "Cost recorded". The #7935 body has no token totals and no wall time.
- Critic N2 (P2): #7628 added the `azure-devops` pack before the owner ruled on #7591. The record did not say so.
- Critic N3 (P2): Decision 2 item 1 required a CutList row for shorten, which conflicted with the recorded shorten batches.
- Architect N1 (P1): Decision 7 described the ADR-127 eval with text that #7891 (`e1e9b557f8`, 2026-11-28) replaced, and left the C1 merge question open.
- Architect N2, N3, N5, N6 (P2): a quoted phrase not in the #7913 body; two conflicting tests in the retire pass condition; two notices that sit in a Muse-only paragraph; a skill name the #7953 body does not use.
- Architect N4 (P2, note only): the owner approval lives in a T3 thread the repository cannot read. The record already names owner acceptance of the ADR as the durable approval.

### Major Changes Made

The orchestrator applied each round 2 fix after it checked the facts:

- #7935 row: "7 runs timed out; their 4 query pairs were dropped and counted (336 scored pairs). Token totals and wall time not recorded."
- Decision 6: one sentence on the #7628 pack added before the #7591 ruling.
- Decision 2 item 1: shorten batches need no CutList row; the owner direction of 2026-11-29 covers them.
- Decision 7: the ADR-127 evidence is the frozen case tree plus per-pass skillopt receipts (`check_skill_rewrite_evidence.py:40-51`, confirmed). C1 merged as #7891 (`e1e9b557f8`, 2026-11-28, confirmed with `git log`). "INFERRED" removed from that line.
- Retire pass condition: the surviving-owner test does not apply; the wrong-route rate is no worse than baseline plus the registered margin.
- Fold plan quotes: "the 18-skill merge plan" and "Fold 2 of 11".
- Notice cells for #7954 and #7959: "(Muse section only)".
- #7953 security line: "a checklist line, 'Security review of the diff returned OK'".

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Disagree-and-Commit. Dissent: N1 (ADR-127 eval text out of date). Would Accept once N1 is fixed. N1 is now applied. |
| critic | Disagree-and-Commit. Dissent: N1 (#7935 cost claim). N1 is now applied. |

### Dissent Recorded

- Architect: the owner approval of 2026-12-01 is not readable from the repository. The record depends on owner acceptance of the ADR itself as the approval of record.
- Critic: the fold and shorten history carries eval debt (no default-cap arm on any fold, missing REQ-9 notices, #7919 aggregate verdict false for `claude-opus-5-5`). The record names the debt but no gate enforces its payment.

## Post-Debate Edits (2026-12-03, PR #7961 review)

Six PR review findings, each checked against the cited source at `d7cb0515ea` (2026-12-01). All six held. The edits change no CutList row and no status. They amend rules in Decisions 2, 4, and 7 as listed below.

| Finding | Evidence | Edit |
|---|---|---|
| move-to-pack required deleting the source the pack build reads | `templates/platforms/hermes.yaml:10` (`sourceDir`), `build/scripts/hermes_pack_checks.py:132-152` (`check_assignment`) | Decision 2: items 3 and 4 split by Disposition; new move-to-pack rule keeps the source |
| Fold eval named the superseded `--renamed-from` | ADR-057 line 340 and line 427; Decision 7 already says the amendment is in effect | Decision 7: states the receipt contract and the predecessor baseline for `pr` |
| RoutingEval checklist omitted REQ-5 split and REQ-7 Copilot arm | Spec REQ-5, REQ-7 | Decision 2 item 2: two lines added |
| Debt RoutingEval had no pre-fold base | Retire PR base holds all 12 folds | Decision 4: before arm at `7e52b8e54d^` (`fa2695d6d2`); pass condition named |
| CutList cited an internal session locator | AGENTS.md Never list: internal refs | Decision 5: locator removed |
| Security review skipped shorten | Spec Security section: every Disposition other than keep | Decision 2 item 5 applies to every non-keep Disposition |

Review of these edits: one critic pass on 2026-12-03 (verdict NEEDS_REVISION, four issues). All four applied: the move-to-pack table row now matches the move-to-pack rule; the debt before arm names the shorten-batch confound; the `pr` predecessor baseline states that `check_skill_rewrite_evidence.py` has no shape for it and the fold PR owns the gap; this entry lists the amended Decisions. No architect pass ran on these edits. They add no gate and change no executable file.

Frontmatter `date` moves to 2026-12-03, because ADR-073 defines it as the last-updated date.

Format edit: the move-to-pack rule and the Decision 7 rename bullet are split into separate lines, so the pre-PR Citation Freshness check reads each citation with its own anchors. No content change.

## Strategic Review

- Chesterton's Fence: PASS. Decision 5 records that #7628 moved both retired skills into a Hermes pack on 2026-11-26 and that the retire reverses it by owner choice. Usage evidence is stated as absent.
- Path Dependence: PASS. The record grants no exceptions. It names past gaps as debt with one owner and one trigger.
- Core vs Context: PASS. The spec rules catalog size as context. The gate and evals stay in-repo.
- Second-System: PASS. The `pr` fold carries a 12 KiB MUST and the recorded 98,191-byte source total.

## Next Steps

- The owner accepts or rejects ADR-131. Acceptance moves `status` to `accepted`, resets `review-by`, and approves the Decision 5 CutList.
- The retire PR (`refactor/retire-ado-skills`) pays the recorded debt: the `## Removed skills` heading and the missing notice lines.
- Each Decision 5 entry runs its admitting RoutingEval before its removal merges.
