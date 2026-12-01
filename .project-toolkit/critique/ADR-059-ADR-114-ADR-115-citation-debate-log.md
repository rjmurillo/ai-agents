# ADR Debate Log: ADR-059, ADR-114, ADR-115 Citation Edits (pr-review fold)

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: .project-toolkit/critique/ADR-108-debate-log-2.md (same edit class)
- **Outcome**: Consensus after fixes
- **Final Status**: accepted

Scope of the edit: path and line-range citations only. The `pr-review` skill folded into `pr-comment-responder`, so three accepted ADRs cited files that moved. The edits are:

- ADR-114: two `.claude/skills/pr-review/pr-review-config.yaml` paths now name `.claude/skills/pr-comment-responder/pr-review-config.yaml`.
- ADR-059: the codex and claude config paths, the `test_run_completion_gate.py` range (2438-2649 to 2445-2656), and four citations of the deleted `templates/skills/pr-review.SKILL.md.tmpl` now cite `src/claude/skills/pr-comment-responder/references/pr-review.md` at the shifted lines.
- ADR-115: `src/claude/skills/pr-review/SKILL.md:106-121` now cites `src/claude/skills/pr-comment-responder/references/pr-review.md:90-106`.

No decision, constraint, status or frontmatter field changed.

## Round 1 Summary

### Key Issues Addressed

- Does any edit change a decision, a constraint, or the meaning of a sentence?
- Does any new citation point at a line that does not support the claim?
- Does the edit need a status change or a full debate panel?

### Major Changes Made

- Architect finding: ADR-059 still cited the deleted template at lines 163, 303, 340 and 466. Fixed. The four citations now point at the reference file. Step 0 text sits at `references/pr-review.md:132-134`, the resolver block at `:88-120`, and the `--pull-request {pr}` line and its closing fence at `:126` and `:130`. The offset from the old template is 20 lines.
- Architect and critic finding: the ADR-115 range 89-106 included line 106, which opens `resolve_pr_review_config() {`. Fixed to 89-105, which covers the root list.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | REJECT as incomplete, not wrong. No edit changes meaning. The six new citations check out against tracked files. Dead citations to the deleted template remained in ADR-059, and ADR-115 line 106 was off by one. Both fixed in this change. Keep status `accepted`, no full panel. |
| critic | APPROVE. Each hunk changes only a cited path or range. Non-blocking findings: the ADR-115 range is not the mechanical shift, and ADR-059 still cited the deleted template. Both match the architect findings and both are fixed. |

### Next Steps

The PR body records these non-frontmatter edits and cites this log. The fixed ranges were checked by reading the reference file at the cited lines after the edit. The architect did not re-review the fixes.

The citation-freshness gate then found two anchors in ADR-059 that sat on the wrong line. Both are citation-only fixes with no wording change. The Exit 3 text cites `references/pr-review.md:134`, the line that holds the exit text. The `{harness}` fill cites `:128` (`--harness {harness}`) and its guidance at `:132`. A reviewer did not re-run on these two edits. The Exit 3 citation sits next to a commit hash that the freshness gate reads as an anchor. That line carries an inline `citation-freshness: ignore` comment with the reason, because the hash names a commit, not the cited line.

Round 2 review (head 01823bd0f, fresh-context `decision-rigor` axis) found two ADR-059 test ranges that the first pass left unshifted: `test_run_completion_gate.py:2080-2290` and `:2291-2666` became `:2087-2297` and `:2298-2673`. The class definitions sit at 2087 and 2298 at HEAD and at 2080 and 2291 on origin/main, a shift of 7. Both are citation-only fixes. The same axis noted ADR-119 line 121 still names the old config path in a transition-window remedy. That line is outside the three ADRs this change edits, so it is left as written and flagged in the PR body.

Devin Review round (fix for the dry-run and per-PR routing findings) added one row to the request-shape table of `references/pr-review.md`. That moved every line citation into that file by one line. ADR-059: `:132-134` became `:133-135`, `:128` became `:129`, the guidance anchor `:132` became `:133`, `:88-120` became `:89-122`, and `:134` became `:135`. ADR-115: `:89-105` became `:90-106`. Each range was checked by reading the reference file at the cited lines. Paths and line numbers changed. No wording changed, and the status stays `accepted`.

## Decision

Both reviewers found no change of meaning. Every objection was a citation gap, and each is fixed. Verdict: accepted. Final Status: accepted.
