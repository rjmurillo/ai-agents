# ADR Debate Log: ADR-119 Decision 14, Stale CLAUDE.md Stub Parenthetical

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: `.project-toolkit/critique/ADR-119-debate-log-6.md`
- **Outcome**: Consensus (2 Accept; no P0 or P1)
- **Final Status**: accepted
- **Records covered**: ADR-119 decision 14, one trailing parenthetical.
- **Panel**: architect and critic. The edit corrects a stale fact in prose. It changes no executable enforcement and no rules gate, so the full panel is not needed.
- **Trigger**: branch `refactor/agents-md-only` deleted every tracked `CLAUDE.md`, including `scripts/github_core/CLAUDE.md` and `scripts/hook_utilities/CLAUDE.md`. Decision 14 said both "still exist", and the `cited-paths-exist` lifecycle check raised its count from 57 to 59.

## Round 1 Summary

### Key Issues Addressed

- The parenthetical said two deleted files still exist. It now says the matching stubs under `scripts/github_core/` and `scripts/hook_utilities/` were deleted later, with every other tracked `CLAUDE.md`, when the repository moved to AGENTS.md-only instruction files.
- The new text cites only the two directories, which exist. `check_adr_lifecycle.py` passes with no violation outside the baseline.

### Major Changes Made

- One parenthetical in decision 14. No decision, consequence, or reversibility step changed.

### Agent Positions

| Agent | Round 1 |
|-------|---------|
| architect | Accept |
| critic | Accept |

### Dissent

- architect (P2): the gate run was not part of the review. The author ran `check_adr_lifecycle.py` after the edit: PASS, 144 violations across 131 records, none outside the baseline.
- critic (P2): the ordering claim "later" was not checked with `git log`. The `.claude/lib` stub deletion is part of decision 14 itself, which predates this branch.
- critic (P2): other ADRs were not swept for stale `CLAUDE.md` claims. The lifecycle check flagged only this one.

### Next Steps

None.
