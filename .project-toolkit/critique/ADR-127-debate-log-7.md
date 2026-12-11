# ADR Debate Log 7: ADR-127 Amendment 2026-12-11, owner decision record

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: `.project-toolkit/critique/ADR-127-debate-log-6.md`
- **Outcome**: Consensus (architect, critic, security, analyst Disagree-and-Commit with fixes applied; independent-thinker Accept after the P0 fix)
- **Final Status**: accepted (unchanged; consensus covers the amendment only)
- **Panel**: architect, critic, independent-thinker, security, analyst. Full panel, because the amendment changes executable enforcement. The high-level-advisor seat was not run: no priority conflict needed a tie-break.
- **Authority**: owner decision D6, 2026-12-11, taken in the parent session: approve the round 4 `pr` skill tree and authorize this one gate change.
- **Date**: 2026-12-11

## Round 1

### Key Issues Addressed
- P0 (independent-thinker): `owner_decides` is true for three or more trees. An agent could edit its own unmerged record to name a fourth tree and clear the cap again.
- P1 (architect, critic, security, analyst): nothing forces owner review of the record; `.github/CODEOWNERS` had no entry for `evals/`.
- P1 (architect, critic, analyst): the agent path never reads the record, while the key pattern accepted the agent form. The amendment did not say skills only.
- P1 (analyst): the record is read only for a gated skill, so the "deleted or changed is a finding" sentence overreached.
- P1 (architect): ADR-057 item 6 repeats the cap sentence.
- P1 (independent-thinker): the cap counts per branch, so a new branch starts at zero.
- P2: duplicate JSON keys, unchecked `decision_id` and `reason` text in findings, wrong key wording in the amendment, missing tests (changed merge-base entry, malformed merge-base record, two head-tree entries, no deciding pass, appended entry beside a merged one).
- P2: a PR-body cross-check of `decision_id`, a date bound, and a merged-result run.

### Major Changes Made
- `decision_findings` takes `first_passes` and `cap`. A record clears the cap only when exactly three trees have a first pass. A fourth tree gets its own finding. Test: `test_a_fourth_tree_cannot_reuse_the_approval`.
- `.github/CODEOWNERS` routes `/evals/skill-rewrites/*/owner-decision.json` to the owner. Amendment item 5 names it and says it binds only where branch protection requires code owner review.
- Skills only. `_KEY` is exactly 64 lowercase hex. The amendment says a capped agent rewrite stays a hard stop.
- The record loads through a duplicate-key-rejecting parser. `decision_id` must look like `D6`; `reason` is one line of at most 500 characters.
- Amendment text now: gated skills only; audit trail, not an authorization; per-branch cap limit; merged-result limit; ADR-057 item 6 governed by this amendment (no edit to ADR-057).
- Ten more tests in `tests/validation/test_skill_rewrite_owner_decision.py`.

### Agent Positions
| Agent | Position |
|-------|----------|
| architect | Disagree-and-Commit. Design fits decision 9 and fails closed. CODEOWNERS, ADR-057 pointer and agent scope conditions applied. |
| critic | Disagree-and-Commit. Skill path matches the text. Agent scope and missing tests fixed. |
| independent-thinker | Block in round 1 on the fourth-tree P0. Accept in round 2. |
| security | Disagree-and-Commit. No P0. CODEOWNERS, duplicate keys, id and reason format applied. |
| analyst | Disagree-and-Commit. No P0. Gated-only wording and missing tests applied. |

### Not adopted
- PR-body cross-check of `decision_id` (security P2, independent-thinker P1): a CI step reading the PR body is a separate change. It would not prove a human wrote the record. Recorded as a limit.
- Date bounds (architect P2, critic P2): the date is informational. Not enforced.
- A new ADR-057 amendment: the pointer sentence in this amendment covers it.
- Counting passes across branches: pre-existing behavior; stated as a limit.

## Round 2

The independent-thinker re-read the revised diff and voted Accept: no P0 left. Residual, accepted and stated in the ADR: the cap counts per branch; authorship is unproven (universal rule 8); CODEOWNERS binds only with required code owner review (setting not verified); an agent on a fresh branch can add three trees and its own record, and only review catches that.

### Next Steps
The fold PR (#8106) adds `evals/skill-rewrites/pr/owner-decision.json` after this change merges, and cites owner decision D6 in its PR body.

## Review follow-up, 2026-12-11

CodeRabbit (PR #8118 review 6306133942) found that an entry bound a tree key and a pass directory name, not the evidence instance. A history rewrite could put a different valid pass under the same directory name and reuse the decision. Change: each entry adds `aggregate_sha256`, and the gate fails an entry whose hash differs from the deciding pass's recorded hash. The change only adds a fail-closed condition, so it narrows what the record can approve. New test: `test_an_owner_decision_for_other_evidence_fails`. Disposition: accepted as a tightening of the panel-accepted design; no panel re-vote, because no accepted invariant changes.

CodeRabbit's second finding (a malformed record that lands with a new, ungated skill blocks later rewrites) is not changed here: the repair path is a PR that replaces the record and carries an owner decision, which reviewers check like any other record edit. Devin's finding (the ruleset requires no approving review, so a contributor can write a record) is the limit item 5 already states; the gate cannot prove human authorship (universal rule 8).

