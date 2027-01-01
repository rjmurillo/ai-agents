# ADR Debate Log 2: Exit Code Table Scope (ADR-035, ADR-033, ADR-066)

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: [ADR-035-amendment-2026-12-31-debate-log.md](ADR-035-amendment-2026-12-31-debate-log.md), closed by consensus
- **Claims ledger**: [ADR-035-amendment-2026-12-31-claims-ledger.md](ADR-035-amendment-2026-12-31-claims-ledger.md)
- **Outcome**: Consensus. 0 Accept, 2 Disagree-and-Commit, 0 Block
- **Final Status**: unchanged. The three ADRs stay `accepted`
- **Date and base**: 2026-12-31, on `675bb9edf` (2026-12-31)

The panel is the reduced one, architect and critic. The edits correct prose. They change no rule, hook, script, or exit code.

## Why a second debate

A code review of the branch found that the corrected text was still broader than the [hooks reference](https://code.claude.com/docs/en/hooks) in four places:

| Place | Correction |
|-------|------------|
| ADR-035 exit-code table | It states its scope, has an Event column, and lists the events with their own rules |
| ADR-035 `onFailure` decision | It names the rejected alternative and the limit on older versions |
| ADR-033 exit 1 row | It says that valid JSON decides when `onFailure` is not `"block"` |
| ADR-066 amendment | It points to ADR-035 for the alternative |

## Round 1

Both seats found the same P1. The draft said that no code inside the script can prevent a crash from letting the action through. That is false, and it contradicted the ADR-035 rule that a gate catches its own errors and exits 2. The draft also left the `mcp_tool` version floor out.

Both seats raised the same two P2 items: "Any" was too broad for WorktreeCreate and WorktreeRemove, and the ADR-033 sentence could be read as if JSON still decides with `"block"` set.

All four items are resolved. The ADRs use the text that the critic supplied, and the seats did not vote again on the applied text.

| Agent | Position |
|-------|----------|
| architect | Disagree-and-Commit, with the P1 fixed before the commit |
| critic | Disagree-and-Commit, with the P1 fixed before the commit |

## Not checked

- Live hook behavior: `NOT RUN`. The claims rest on the hooks reference, read 2026-12-31.
