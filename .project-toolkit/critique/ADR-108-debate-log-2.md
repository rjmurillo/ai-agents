# ADR Debate Log: ADR-108 Template-Owned Skill Files (citation edit)

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: .project-toolkit/critique/ADR-108-debate-log.md
- **Outcome**: Consensus
- **Final Status**: accepted

Scope of the edit: one sentence in the "Declarative transform" table cell. A backticked path to `.claude/skills/security-detection/SKILL.md` becomes the words "the `SKILL.md` of the former `security-detection` skill". The skill was folded into `review` in the same change set (commit 520b22a72, 2026-11-30), so the path no longer resolves. The ADR lifecycle ratchet `cited-paths-exist` counted the dead path as a new violation (57 to 58 on 2026-11-30). The decision, constraints, and status of the ADR do not change. No frontmatter field changes.

## Round 1 Summary

### Key Issues Addressed

- Does the edit change the ADR decision, constraints, or the meaning of the sentence?
- Does the new wording lose a fact a reader needs, or add a false claim?
- Does the edit need a status change or a full debate panel?

### Major Changes Made

- The dead path is replaced with plain words that name the former skill.
- No other ADR text changed.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | APPROVE. The edit keeps the historical fact (three canonical files needed the `\{{` escape) and the count of three. "Former" matches the existing wording for the `testing` rule in the same list. Merge as a non-frontmatter edit with status `accepted`. No debate panel is needed. Optional: point to the new home of the file. |
| critic | APPROVE. No needed fact is lost and no false claim appears. Grammar holds: the list stays an unconjoined comma series and "each carrying" still agrees with three items. Nit: record the edit in the PR body. |

### Next Steps

The PR body records this non-frontmatter edit and cites this log. The optional pointer to the new home of the file is not added, because the sentence is a dated historical note.

## Decision

Accepted by both reviewers. Verdict: accepted, no objections. Final Status: accepted.
