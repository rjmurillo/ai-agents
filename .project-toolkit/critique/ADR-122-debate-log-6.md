# ADR Debate Log: ADR-122 item 10 review-by closure

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: [ADR-122-debate-log-5.md](ADR-122-debate-log-5.md)
- **Outcome**: Consensus
- **Final Status**: accepted

## Scope

ADR-122 item 10 set `review-by: 2026-12-20` to bound a one-time waiver of eight score-drop records for issue #7493.
The prose said: "If #7493 has not merged by then, item 10 is reviewed again."
The date passed at 2026-12-21 UTC.
`scripts/validation/check_adr_lifecycle.py` then reported `review-by-past-due`.
That failed the ADR Lifecycle Frontmatter ratchet in `pre_pr.py` for every branch, and the `pre_pr` tests in CI with it.
The review ran as architect plus critic, because the change closes a review date and adds no executable enforcement.

## Round 1 Summary

### Key Issues Addressed

- Did the re-review condition fire? No. PR #7523 closed #7493 with merge commit a6ccc9e6ff on 2026-11-23 Pacific time (2026-11-24 UTC), 27 days before the date.
- Are the item 10 records inactive? Yes. The architect checked all eight records in `.qualityrc.json`. Each base blob equals its file at a6ccc9e6ff^1 (2026-11-23), and each head blob equals its file at a6ccc9e6ff. At main 2468595eca (2026-12-20) no file's blob matches its base blob, so no record can match. That confirms the ADR's statement "Records go inactive once these files merge."
- Null or a new date? Null. ADR-073 gives a condition-triggered revisit no `review-by`, and a new date would invent a deadline the record never set. A new date would also fail every branch again whenever the removal slips.
- Prose: changing only the frontmatter left the item 10 text naming a live deadline and claiming that the follow-up pull request removes the field. Both reviewers required the prose to record the outcome.
- Follow-up tracking: the ADR said #7493's closing comment records the removal follow-up. The critic read the 5 comments on #7493. All 5 are decision records (D1/D2, D5, D9, D12, D13), and none names the removal. Issue searches found no removal issue.

### Major Changes Made

- Frontmatter: `review-by: 2026-12-20` became `review-by: null`, and `date` became 2026-12-21.
- Item 10 prose now records the outcome in the past tense: the condition never fired, the 2026-12-21 review set the field to null, and the record removal is still pending.
- The follow-up paragraph now states that no issue tracked the removal on 2026-12-21. The pull request that carries this change flags the gap. It does not file an issue, because agents flag issues and do not file them without authorization.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | REVISE, then accept: keep null; rewrite the item 10 prose as an outcome; set `date`; add this log. Dissent, non-blocking: nothing forces the record removal once the date is gone. |
| critic | REVISE, then accept: keep null; record the outcome in the prose; correct the claim that #7493 tracks the follow-up. |

Both positions are met by the changes above.

### Next Steps

The follow-up that removes the eight item 10 records still has no tracking issue.
It removes them from `.qualityrc.json`, `src/claude/skills/code-qualities-assessment/scripts/assess.py`, `scripts/ai_review_common/verdict.py` and their generated mirrors.
The owner decides whether to file it.
