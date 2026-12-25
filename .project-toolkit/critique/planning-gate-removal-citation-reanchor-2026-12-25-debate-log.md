# ADR Debate Log: citation re-anchor after the planning artifacts gate removal

## Scope

This log covers four line-number corrections and two historical markers in four
ADRs. The removal of the Planning Artifacts gate deleted lines from `lefthook.yml`
and `scripts/validation/pre_pr_sequence.py`, so later lines moved up. Each marker
sits at the end of its existing line, so no ADR-100 line moves.

| ADR | Citation before | Citation after |
|---|---|---|
| ADR-036 | `lefthook.yml:315-339` | `:310-334` |
| ADR-078 | `pre_pr_sequence.py:740` | `:733` |
| ADR-100 | `lefthook.yml:527` | unchanged, marked historical |
| ADR-100 | `scripts/detect_scope_explosion.py:492` | unchanged, marked historical |
| ADR-131 | `pre_pr_sequence.py:571` | `:570` |
| ADR-131 | `pre_pr_sequence.py:586` | `:585` |

No ADR decision, status, budget, or enforcement rule changes. The removal
decision is not reviewed here. Its record is
`.project-toolkit/analysis/planning-artifacts-gate-chestertons-fence.md`.

## Review

The panel is the reduced one that `adr-review` sets for a prose-only edit:
architect and critic. Each ran as a separate read-only agent on commit
`1a0af4cccf` (2026-12-25).

| Reviewer | Position | Evidence and finding |
|---|---|---|
| architect | Block, then see Resolution | The moved citations land on the named text. Both ADR-100 markers credited item 4 with the deletion. PR #5893 (`23ad6e4290`, 2026-09-22) made it. |
| critic | Disagree-and-Commit | The four moves are identical at base and HEAD. The marker on ADR-100 line 267 also exempts a live ADR-049 citation on that line. |
| author | Accept | A script built the line map from `git diff -U0` against merge base `76500ebbd6` (2026-12-25) and asserted that each mapped line has the same text in both versions. |

## Resolution

- **Architect finding, fixed**: both ADR-100 markers and the REQ-023 marker now
  name PR #5893.
- **Critic finding, accepted as a limit**: to split the line would move every
  later ADR-100 line and make another citation stale.

## Outcome

The architect rechecked the corrected markers on 2026-12-25 and moved from Block
to Accept. The ADR edits correct line numbers and add comments. They change no
decision, status, or rule.
Final positions: architect Accept, critic Disagree-and-Commit.
