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

## Self-review

| Reviewer | Position | Evidence |
|---|---|---|
| self-review | Accept | A script built the line map from `git diff -U0` against merge base `76500ebbd6` (2026-12-25) and asserted that each mapped line has the same text in both versions. A second check compared the cited lines one by one: the moved lines are identical. For ADR-100, `git ls-files scripts/detect_scope_explosion.py` returns nothing and `lefthook.yml` has no scope job, so a new line number would point at unrelated text. |

This is a reduced self-review by the agent that made the change. No architect or
critic agent reviewed it. A separate spec-compliance review of the whole change
found the ADR-036 shift. The edit is a mechanical re-anchor of the kind accepted
in `ADR-131-citation-reanchor-2026-12-10-debate-log.md`, and the check is
deterministic.

## Outcome

Accepted. Apply the four line-number corrections and the two markers. They clear
both passes of the citation freshness gate and record no architectural decision.
