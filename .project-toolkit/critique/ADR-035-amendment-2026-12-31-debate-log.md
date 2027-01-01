# ADR Debate Log: Exit Codes and Hook Semantics (ADR-035, ADR-066, ADR-033)

Claims ledger: [ADR-035-amendment-2026-12-31-claims-ledger.md](ADR-035-amendment-2026-12-31-claims-ledger.md)

## Summary

- **Rounds**: 2 of 10
- **Prior debate logs**: [ADR-035-amendment-debate-log.md](ADR-035-amendment-debate-log.md), [ADR-033-debate-log.md](ADR-033-debate-log.md), [ADR-033-session-log-retirement-debate-log.md](ADR-033-session-log-retirement-debate-log.md)
- **Outcome**: Consensus. 2 Accept, 4 Disagree-and-Commit, 0 Block
- **Final Status**: unchanged. ADR-035, ADR-066, and ADR-033 stay `accepted`
- **Date and base**: 2026-12-31, on `95f70af2f` (2026-12-31)

The same panel read the ADR-040 and ADR-123 amendments. Those findings are in `ADR-040-amendment-2026-12-31-debate-log.md`.

The six seats ran as Claude Code subagents with one shared brief. They all run on one model family, so their agreement is not six independent proofs.

## Round 1 Summary

### Key Issues Addressed

- The text told gate authors to set `onFailure: "block"` without naming the events where the field has no effect.
- The reserved-code table missed `validate_threat_model.py` (10) and three `evals/workflow_value` programs (64, 70).
- One ADR-035 line contradicted the new event table.
- ADR-066 D2, D5, and D8 disagreed with the amended ADR-035.
- ADR-033 still listed two retired gates and said that a hook cannot be bypassed.

### Major Changes Made

- ADR-035 and ADR-066 name the `onFailure` event limits and the version floor.
- ADR-035 states the JSON-only stdout rule, the text match for missing scripts, and the exit codes of each interpreter.
- The reserved-code table holds codes 7, 10, 11, 64, and 70 with every script found.
- ADR-066 D8 names a recovery path for a gate that cannot start.
- ADR-033 records both retired gates with their dates.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Disagree-and-Commit |
| critic | Disagree-and-Commit |
| independent-thinker | Block: missing `onFailure` limits |
| security | Disagree-and-Commit |
| analyst | Disagree-and-Commit |
| high-level-advisor | Block: incomplete reserved-code table |

## Round 2 Summary

### Key Issues Addressed

- P1, five seats: `wv_isolation_probe_script.py` wraps no command, so the sentence under the reserved-code table was false.
- P1, two seats: ADR-066 D8 told authors to narrow a gate with an `if` rule. The hooks reference calls that filter best-effort, so a narrow rule can skip the gate.
- P2: three wording fixes in ADR-035, ADR-066, and ADR-033.

### Major Changes Made

- ADR-035 states what each of the three programs does.
- ADR-066 D8 allows an `if` rule only when it covers every form of the gated action. A deny rule, pre-push, or CI backs the gate.
- ADR-066 D8 gives the recovery as `--settings '{"disableAllHooks": true}'`. A project-level `false` overrides a user-level `true`, so the user setting is not enough.
- ADR-033 no longer says that `adr-review-policy` runs on session-protocol changes.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accept, after the ADR-035 sentence is replaced |
| critic | Disagree-and-Commit |
| independent-thinker | Disagree-and-Commit. The Block is cleared |
| security | Disagree-and-Commit |
| analyst | Disagree-and-Commit |
| high-level-advisor | Accept, after the ADR-035 sentence is replaced |

All P1 fixes after the vote use the text that the seats supplied. The seats did not vote again on the applied text. The security and independent-thinker seats gave different D8 wordings: the first kept MUST for the `if` rule and the second asked for SHOULD. The applied text uses SHOULD and keeps both conditions.

## Gate escapes

Ledger rows H10, R3, R4, R7, R11, and R17 said `VERIFIED` before round 1, but the panel found each one incomplete. The rows now carry the corrected evidence.

## Dissent and deferrals

- `systemMessage` stays a SHOULD in ADR-035. Some events discard the field, so a MUST cannot hold for every hook. The architect seat accepted this in round 2.
- ADR-066 D5 rows that say "Pending #2271" stay. The amendment does not touch their subject.
- The wording of ADR-066 D6 item 4 stays for the same reason.
- No script changes its exit code. The panel accepts documented exceptions over a break for current callers.

## Not checked

- Live `onFailure` behavior: `NOT RUN`.
- Copilot CLI rows: `UNAVAILABLE`. No seat read a Copilot source.

## Strategic review

| Lens | Assessment |
|------|------------|
| Chesterton's Fence | PASS. Codes 7, 10, and 11 stay because current callers branch on them. |
| Path Dependence | PASS. The change is text plus constants, so a revert restores the old state. |
| Core vs Context | N/A. No capability is built or bought. |
| Second-System Effect | PASS. No new gate, exit code, or hook is added. |

Overall strategic assessment: APPROVED. No blocking issue.
