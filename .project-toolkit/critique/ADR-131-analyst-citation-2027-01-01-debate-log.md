# ADR Debate Log: ADR-131 analyst citation moves two lines

## Scope

This log covers one line-number correction in ADR-131. The removal of two deepwiki
grants from `src/claude/agents/analyst.md` moved every later line up by two. The
citation of `prose-self-check` moves from line 45 to line 43. No ADR decision, status,
budget, or enforcement rule changes.

## Panel

A prose-only edit takes the reduced panel of architect and critic. Each ran as a
separate read-only agent on `ba3dfe21ba` (2027-01-01) plus the uncommitted ADR edit.

| Reviewer | Position | Evidence |
|---|---|---|
| architect | Accept | The old line on `main` and the new line hold the same text. The one other ADR-131 citation into a file this branch changes, line 42 of the orchestrator pre-close partial, is still correct. |
| critic | Accept | The two lines are byte-identical. No other file under `.project-toolkit/architecture` cites a line in the six changed agent files. |

## Findings

- **Critic, not applied**: a line number is fragile, and quoting the text would be
  sturdier. This change keeps the form that the ADR uses.
- **Critic, no edit**: `ADR-131-technical-writing-fold-2026-12-08-debate-log.md` still
  names line 45. It is a dated record and quotes the text.

## Outcome

Accepted. Apply the one edit.
