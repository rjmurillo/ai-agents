# ADR Debate Log: ADR-058 Agent Eval Discipline, amendment 2026-12-28

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: `.project-toolkit/critique/ADR-058-third-amendment-debate-log.md`
- **Outcome**: Consensus
- **Final Status**: accepted (unchanged)
- **Date**: 2026-12-28
- **Subject**: name the current eval model in the symmetry table (issue #7652)
- **Claims ledger**: `.project-toolkit/critique/ADR-058-claims-ledger.md`

## Panel size

Architect and critic. `AGENTS.md` asks for the full panel only when an ADR change touches executable enforcement or a rule that other gates read. No check reads the ADR-058 symmetry table, so the reduced panel applies. Both seats ran on Opus. Security, analyst, independent-thinker, and high-level-advisor: NOT RUN.

## Related work

- #7652 is the contract. Line 100 of the ADR asks for a methodology amendment when the model changes.
- #3905 decided that `default_panel()` stays generic. The change here keeps that.
- #7651 (gateway support for the `claude-api` cell) closed as not planned on 2026-12-28, so a hub run needs the `claude-cli` transport.

## Before round 1: refuting seat

One `analyst` seat on Haiku tried to refute the claims ledger. It found 4 factual errors in the draft. All 4 were corrected before round 1. The ledger lists them.

## Round 1

| Agent | Position |
|---|---|
| architect | Disagree-and-Commit |
| critic | Block |

| Id | Priority | Finding | Answer |
|---|---|---|---|
| K1 | P0 | The draft said that the project's own transport rejects the old id. With no provider set, the runner posts to `https://api.anthropic.com`, which nobody probed. | Fixed. The Why paragraph separates the hub from the direct API. |
| K2 | P1 | `default_panel()` still named two ids that the hub rejects, so the first acceptance item of #7652 was not met. | Fixed. It names `claude-opus-5-5` and `claude-sonnet-5-5`, and a test covers it. |
| A2, K3 | P1 | "No longer runs" read as a retirement. The evidence is a billing refusal. | Fixed. The text quotes the error and says that it is an account state. |
| A1 | P1 | The "Enforced (automated gates)" table still promised temperature 0 on every call. | Fixed. The row says "requested". |
| K4 | P2 | "Edits one constant and this table" missed runners that pin their own id. The eval README named the old sweep default. | Fixed in both files. |
| A3, K5 | P2 | The variance gate needs `temperature=0`, and `claude-cli` drops it. | Fixed. A consequence states it. |
| A4 | P2 | The list of paths that drop the setting left out OpenAI reasoning models and Copilot CLI. | Fixed. |
| A5, K6 | P2 | The ADR cites this log before it existed. | Closed by the commit that carries both files. |

**Gate escapes.** A1, K1, and K2 passed the ledger and the refuting seat, because the ledger checked only the new text. A1 was in an older table, K1 was an implied claim, and K2 was in code that the ADR does not name.

## Round 2

| Agent | Position |
|---|---|
| architect | Accept |
| critic | Accept |

The critic found no new factual error. It asked for a ledger row on the `claude-opus-5-5` probe, and the ledger has it now.

| Id | Priority | Finding | Answer |
|---|---|---|---|
| A6 | P2 | "Only through the `claude-cli` transport" was too absolute, because the `openai` provider follows any `OPENAI_BASE_URL`. | Fixed with the architect's text. |

## After consensus

The GPT Sol review of the branch found one wrong date. The reference list gave the amendment date (2026-12-28) for issue #7652. GitHub shows that the issue opened on 2026-11-26. The date is fixed. No decision text changed, so both positions stand.

## Strategic checks

- **Reason for the old value**: `claude-sonnet-4-6` was the working default when the spike ran on 2026-05-03. Its numbers stay as history.
- **Reversibility**: revert `DEFAULT_MODEL` and the table text. No data moves.
- **Scope**: no verdict, threshold, or cadence rule changes.
