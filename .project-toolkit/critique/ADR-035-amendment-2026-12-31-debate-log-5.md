# ADR Debate Log 5: Where Exit 2 Is Portable (ADR-035, ADR-066, ADR-008)

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: [ADR-035-amendment-2026-12-31-debate-log-4.md](ADR-035-amendment-2026-12-31-debate-log-4.md), closed by consensus
- **Claims ledger**: [ADR-035-amendment-2026-12-31-claims-ledger.md](ADR-035-amendment-2026-12-31-claims-ledger.md), rows C1 to C3 are new
- **Outcome**: Consensus. 2 Accept, 0 Disagree-and-Commit, 0 Block
- **Final Status**: unchanged. ADR-035, ADR-066, and ADR-008 stay `accepted`
- **Date and base**: 2027-01-01 (UTC), on `6373407e5` (2026-12-31)

The panel is the reduced one, architect and critic, both new to this record. The edits change prose only. No hook, script, or exit code changes.

## Why a fifth debate

The last `/review` round left Low wording findings open. The fix for one of them made an older error visible. ADR-035 called exit 2 the only block that works on both harnesses, on every event. The Copilot CLI reference contradicts that for Stop and SubagentStop.

This log also replaces one P2 row of debate log 4, "The JSON form is not portable to Copilot CLI". The Copilot CLI reference documents that form for `agentStop` and `subagentStop`.

## Claims

Checked against the [Copilot CLI hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference), read 2027-01-01 (UTC), and the [Claude Code hooks reference](https://code.claude.com/docs/en/hooks), read 2026-12-31.

| Claim | Result |
|-------|--------|
| On Copilot CLI, exit 2 warns by default and denies on `preToolUse` and `permissionRequest` | `VERIFIED` |
| On Copilot CLI, `decision: "block"` with a `reason` blocks `agentStop` and `subagentStop` | `VERIFIED` |
| A config-file `userPromptSubmitted` hook has no documented block | `VERIFIED` |
| On TeammateIdle, and on TaskCompleted at the end of a teammate's turn, `continue: false` wins over the block of another hook | `VERIFIED` |
| A `TaskUpdate` call ignores `continue: false` | `VERIFIED` |

## Round 1

Proposal: say that Copilot CLI shares the block JSON on Stop and SubagentStop, limit the `continue: false` statement to the events that document it, split the two new decisions into two bullets, and name the ADR-066 D2 exception in ADR-008. Both seats voted Disagree-and-Commit.

| Priority | Finding | Resolution |
|----------|---------|------------|
| P1 | The Cross-Harness section still calls exit 2 the only portable block on every event | Limited to PreToolUse, and a correction row added |
| P1 | A shared Stop gate that follows the default, exit 2, does not block on Copilot CLI | ADR-035, ADR-066 D2, and both guides now require the JSON form for a shared gate there |
| P2 | The `continue: false` text covers exit 2 only | "a block in either form" restored |

## Round 2

The critic voted Accept. The architect voted Accept on condition that three replacements go in word for word. They are in.

| Priority | Finding | Resolution |
|----------|---------|------------|
| P1 | The blocking-events row of the block bar still calls exit 2 portable without a limit | Limited to PreToolUse, with the shared gate case named |
| P2 | The decision bullet omits the new rule for a shared gate. Both seats reported it | Rule added |
| P2 | "it works on" no longer points to the JSON form | "the JSON form works on" |

| Agent | Position |
|-------|----------|
| architect | Accept |
| critic | Accept |

## After round 2

A `/review` architect found that ADR-035 said "Six rules" above a list of seven. The sentence now gives no count. No rule changed, so the votes stand.

## Not checked

- Live hook behavior on either harness: `NOT RUN`.
