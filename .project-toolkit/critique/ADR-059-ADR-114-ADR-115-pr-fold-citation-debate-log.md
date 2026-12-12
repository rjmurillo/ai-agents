# ADR Debate Log: ADR-059, ADR-114, ADR-115 Citation Edits (pr family fold)

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: .project-toolkit/critique/ADR-059-ADR-114-ADR-115-citation-debate-log.md (same edit class)
- **Outcome**: Consensus after fixes
- **Final Status**: accepted

Scope of the edit: path citations only. ADR-131 Decision 5 folds `pr-comment-responder`, `maintainer-review`, `reviewer-findings`, `takeover`, and `modernize` into a new `pr` skill. The files under `src/claude/skills/pr-comment-responder/` and its mirrors moved to `src/claude/skills/pr/`, so three accepted ADRs cited paths that no longer exist. The edits are:

- ADR-059: six citations. `src/codex/skills/pr-comment-responder/pr-review-config.yaml:30`, `src/claude/skills/pr-comment-responder/pr-review-config.yaml:103-109`, and four `src/claude/skills/pr-comment-responder/references/pr-review.md` citations (`:133-135`, `:89-122`, `:135`, `:129`) now name the `pr` directory. Line numbers did not change.
- ADR-114: two `.claude/skills/pr-comment-responder/pr-review-config.yaml` paths now name `.claude/skills/pr/pr-review-config.yaml`.
- ADR-115: `src/claude/skills/pr-comment-responder/references/pr-review.md:90-106` now names `src/claude/skills/pr/references/pr-review.md:90-106`.

No decision, constraint, status, or frontmatter field changed.

## Round 1 Summary

### Key Issues Addressed

- Does any edit change a decision, a constraint, or the meaning of a sentence?
- Do the cited lines still hold the content each ADR sentence claims?
- Does any other ADR still cite a moved path?

### Major Changes Made

- Architect and critic finding: ADR-115 line 67 still cited `src/claude/skills/pr-comment-responder/references/pr-review.md:90-106`. Fixed. Lines 90 to 106 of the moved file still open with `resolve_pr_scripts_dir() {` and close with `}`.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | REJECT as incomplete, not wrong. Each hunk swaps only the path segment. Every cited line range checks out against the moved file and against `670cdb8d2`: `pr-review.md` keeps 335 lines, and its changed lines (3 to 6, 12, 24, 116 to 117, 121, 181 and later) fall outside 129, 133 to 135, and 135, and inside 89 to 122 only as path changes. Required fix: ADR-115 line 67. ADR-131 lines 158, 166, and 191 are dated plan and measurement records, so they stay. ADR-119 line 61 names a prompt file, not a skill path. |
| critic | APPROVE, incomplete: the same ADR-115 citation. All new paths exist. Keep status `accepted`. No full panel: the precedent log used architect plus critic for this class. |

### Next Steps

The PR body records these non-frontmatter edits and cites this log. The ADR-115 fix was checked by reading the moved file at lines 90 and 106 after the edit. The reviewers did not re-run on that one-path fix.

## Decision

Both reviewers found no change of meaning. The one objection was a missed citation of the same class, and it is fixed. Verdict: accepted. Final Status: accepted.

## Follow-up: ADR-059 line 330 line range

The pre-PR gate `Citation Freshness (reverse pass)` found one more stale citation of the same class. ADR-059 line 330 cited `tests/skills/github/test_run_completion_gate.py:2445-2656`. The fold branch changes that file (21 insertions, 32 deletions). The edits above the block remove 9 net lines, so the block moved up by 9 lines. The citation now reads `2436-2647`. Check: line 2436 at HEAD and line 2445 at `origin/main` `57ec46508` both read `def test_missing_script_stays_blocking(self, git_repo, capsys):`, and lines 2645 to 2647 at HEAD equal lines 2654 to 2656 at `origin/main`. Only the line numbers changed, not the meaning. No reviewer re-ran on this line-number fix, as with the ADR-115 fix above. Final Status: accepted.
