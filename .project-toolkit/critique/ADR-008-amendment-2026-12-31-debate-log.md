# ADR Debate Log: Hook Host Facts in ADR-008 and ADR-082 (2026-12-31)

Claims ledger: [ADR-008-amendment-2026-12-31-claims-ledger.md](ADR-008-amendment-2026-12-31-claims-ledger.md)

## Summary

- **Rounds**: 2 of 10
- **Prior debate logs**: [ADR-008-debate-log-2.md](ADR-008-debate-log-2.md), [ADR-082-debate-log.md](ADR-082-debate-log.md)
- **Outcome**: Consensus. 2 Accept, 0 Block
- **Final Status**: unchanged. ADR-008 and ADR-082 stay `accepted`
- **Panel**: reduced (architect, critic). The edits correct facts about the Claude Code host. They change no decision, no code, and no text that a gate or a test reads. The architect seat checked this and agreed
- **Date and base**: 2026-12-31, on `b20e5de1b` (2026-12-31)

The refuting seat ran before the panel. It found that no live hook exits 2 on a missing lib, which the ADR-008 bullet claimed for every hook. The bullet changed before round 1.

## Round 1 Summary

### Key Issues Addressed

- critic, P1: "any other non-zero code does not block" is false when the hook prints valid JSON. ADR-008 now names that case.
- architect, P1: the ADR-082 Consequences bullet said that Claude ignores merged stdout after a nonblocking error on every event. A PreToolUse group prints JSON, and Claude reads it.
- architect, P1: the ADR-008 design principle on line 310 contradicted ADR-066 D4. It now follows the hook class.
- critic, P2: a blocking hook that runs through the dispatcher does not fail closed on a missing lib. ADR-008 now says so.
- critic, P2: merged text that is itself one JSON object is not plain text. ADR-082 now has that condition.

### Major Changes Made

- All P1 and P2 replacement texts from both seats are in the ADRs and the ledger. None is deferred.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Disagree-and-Commit |
| critic | Disagree-and-Commit |

## Round 2 Summary

### Key Issues Addressed

- Neither seat found a false sentence in the two ADRs.
- Both seats found that the ledger scope left out two edited passages, and the critic asked for a row on the fail-mode bullet. The ledger now has both.

### Major Changes Made

- Ledger only: scope sentence and row T9.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accept |
| critic | Accept |

## Not Checked

- Live Claude Code host behavior for these cases: NOT RUN. The claims rest on the hooks reference and on probes of the dispatcher.
