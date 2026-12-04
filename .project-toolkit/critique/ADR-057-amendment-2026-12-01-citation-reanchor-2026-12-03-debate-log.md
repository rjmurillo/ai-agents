# ADR Debate Log: re-anchor two citations in ADR-057 Amendment 2026-12-01

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus
- **Final Status**: unchanged (accepted)
- **Scope**: two citations in `.project-toolkit/analysis/ADR-057-amendment-2026-12-01-agent-corpus-migration.md`, lines 7 and 14.
- **Panel**: reduced panel, architect and critic. The edit changes no executable enforcement and no rule another gate reads. No script, workflow, or test reads the amendment file.
- **Prior debate logs**: `.project-toolkit/critique/ADR-057-debate-log-5.md`, closed, which accepted Amendment 2026-12-01 (5 Accept, 1 Disagree-and-Commit), and `.project-toolkit/critique/ADR-057-debate-log-6.md`, closed, which accepted the move of the amendment text to its analysis file. This log is a new debate for a post-acceptance citation edit.
- **Precedent**: `.project-toolkit/critique/ADR-131-receipt-gate-citation-reanchor-2026-12-03-debate-log.md`.

Branch `t3/agent-corpus-gate-receipts` (PR A2) makes these two edits and no other edit to the amendment. `git diff origin/main...HEAD --word-diff=plain` shows only these spans:

1. Line 7: `_JUDGE_PATHS`, `check_skill_rewrite_evidence.py:248` became `JUDGE_PATHS`, `check_skill_rewrite_evidence.py:268`.
2. Line 14, item 6: `evals/agents/run.py:140` became `evals/agents/run.py:155`.

## Evidence

Both seats read the cited lines at branch head `7a5f4861a7` and at `origin/main` (merge base `1c324d7564`) on 2026-12-03.

- `scripts/validation/check_skill_rewrite_evidence.py`: line 248 on `origin/main` is `_JUDGE_PATHS = (`. Line 268 on the branch is `JUDGE_PATHS = (`. The branch renamed the constant and moved it. Its consumer, `judge = sorted(p for p in paths if p.startswith(JUDGE_PATHS))`, is the same prefix refusal. The branch adds the agent runner files and `evals/agents/_trust/` to the tuple, so the sentence on line 7 still holds, and the gate enforces it more strictly.
- `evals/agents/run.py`: line 140 on `origin/main` and line 155 on the branch both read `shutil.copytree(source, cases / agent)`. The branch added `guards.require_regular_inputs(repo, source)` and other lines above it.
- `uv run python scripts/validation/citation_reverse_pass.py` at the branch head: 20 inbound citations to 98 changed files, 0 stale, exit 0.

## Round 1 Summary

### Key Issues Addressed

- Whether a citation-only edit to an accepted amendment can use the reduced panel. It can: the edit changes no decision, status, requirement, or enforcement rule, and no gate reads the file.
- Whether each new citation holds the code the old one held. Both do.
- Whether other citations in the amendment are stale. The critic read `SPEC-plugin-eval-migration.md:352` and `skill_rewrite_receipt.py:61-62`. Both hold.

### P2 items (documented, not changed)

- `.project-toolkit/critique/ADR-057-claims-ledger.md:104`, in the section read on 2026-11-28, names `_JUDGE_PATHS`. That section is a dated reading, so it stays as written.
- Amendment item 4 (line 12) names three judge paths PR A2 adds. The branch also makes the two other agent runner modules judge paths. The sentence does not claim a full list, and the comment above the judge path tuple sets the rule ("any module the check or runner imports"). A change to that text is a decision edit, outside a citation-only debate.
- `ADR-057-debate-log-6.md` cites `run.py:140`. A closed debate log records its own date, so it stays as written.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accept. No P0 or P1. Raised the claims ledger P2. |
| critic | Accept. No P0 or P1. Raised the item 4 P2. |

## Decision

Both seats accept the two citation re-anchors. No ADR requirement, status, or enforcement behavior changes.
