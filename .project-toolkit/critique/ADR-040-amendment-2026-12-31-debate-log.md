# ADR Debate Log: Skill Tool Grants and Hook Mappings (ADR-040, ADR-123)

Claims ledger, rows S1 to S7: [ADR-035-amendment-2026-12-31-claims-ledger.md](ADR-035-amendment-2026-12-31-claims-ledger.md)

## Summary

- **Rounds**: 2 of 10
- **Prior debate logs**: [ADR-040-amendment-2026-08-14-model-pin-examples-debate-log.md](ADR-040-amendment-2026-08-14-model-pin-examples-debate-log.md), [ADR-123-debate-log-5.md](ADR-123-debate-log-5.md)
- **Outcome**: Consensus. 2 Accept, 4 Disagree-and-Commit, 0 Block
- **Final Status**: unchanged. ADR-040 and ADR-123 stay `accepted`
- **Date and base**: 2026-12-31, on `95f70af2f` (2026-12-31)

One panel read all five amended ADRs together. The exit-code findings are in [ADR-035-amendment-2026-12-31-debate-log.md](ADR-035-amendment-2026-12-31-debate-log.md).

## Round 1 Summary

### Key Issues Addressed

- ADR-040 Section 6 moved a MUST from `allowed-tools` to `disallowed-tools` without calling it a new decision.
- The text did not say that `disallowed-tools` lasts only for the rest of the turn.
- The draft dropped a dated 2026-04-30 note from ADR-040.

### Major Changes Made

- ADR-040 labels the MUST as a new decision, states that no skill uses `disallowed-tools` on 2026-12-31, and gives the turn limit.
- ADR-040 has its 2026-04-30 note again.
- ADR-123 labels the `hooks` mapping rule as a new, narrow decision.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Disagree-and-Commit |
| critic | Disagree-and-Commit |
| independent-thinker | Block, on ADR-035 text only |
| security | Disagree-and-Commit |
| analyst | Disagree-and-Commit |
| high-level-advisor | Block, on ADR-035 text only |

## Round 2 Summary

### Key Issues Addressed

- No seat raised a P0 or P1 finding against ADR-040 or ADR-123.
- The critic and architect seats confirmed the MUST label, the turn limit, and the restored note.

### Major Changes Made

- None during the round. After the vote, the ADR-040 amendment and Section 6 were condensed to meet the 500-line cap in `check_adr_lifecycle.py`. The claims and decisions did not change, so no seat voted again.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accept |
| critic | Disagree-and-Commit |
| independent-thinker | Disagree-and-Commit |
| security | Disagree-and-Commit |
| analyst | Disagree-and-Commit |
| high-level-advisor | Accept |

## Dissent and deferrals

- ADR-040 still holds stale paths: the `SkillForge` casing and `build/Generate-Agents.ps1`. They predate this change and the pull request lists them.
- No separate refuting seat read ledger rows S1 to S7 before the panel. The analyst seat checked S3 in the panel.

## Strategic review

| Lens | Assessment |
|------|------------|
| Chesterton's Fence | PASS. Section 6 meant to limit tools. The field it used never did that, so the rule now names the field that does. |
| Path Dependence | PASS. No skill changes its tool list, so a revert restores the old state. |
| Core vs Context | N/A. No capability is built or bought. |
| Second-System Effect | PASS. The parser accepts one more documented shape and nothing else. |

Overall strategic assessment: APPROVED. No blocking issue.
