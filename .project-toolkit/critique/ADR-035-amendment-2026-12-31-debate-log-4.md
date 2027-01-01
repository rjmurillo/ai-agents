# ADR Debate Log 4: Block JSON on Events With the Missing-Script Exception (ADR-035, ADR-066)

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: [ADR-035-amendment-2026-12-31-debate-log-3.md](ADR-035-amendment-2026-12-31-debate-log-3.md), closed by consensus
- **Outcome**: Consensus. 2 Accept, 0 Disagree-and-Commit, 0 Block
- **Final Status**: unchanged. ADR-035 and ADR-066 stay `accepted`
- **Date and base**: 2026-12-31, on `7e548719c` (2026-12-31)

The panel is the reduced one, architect and critic, both new to this record. The edits change prose only. No hook, script, or exit code changes.

## Why a fourth debate

Debate 3 rejected block JSON at exit 0, because it breaks this repository's own exit 2 rule for class 1.
The owner's instruction for this change says that the published Claude Code guidance wins each conflict with a repository rule.
Later reviewers said that the reason does not follow that instruction. That is new evidence, so the decision reopens.

## Claims

Checked against the [hooks reference](https://code.claude.com/docs/en/hooks), read 2026-12-31, and the repository.

| Claim | Result |
|-------|--------|
| The page tells a hook on these events to print block JSON and exit 0 when its script path is right but stderr holds a phrase | `VERIFIED` |
| The page says "To enforce a policy, use `exit 2`" | `VERIFIED` |
| `decision: "block"` blocks on all five events | `VERIFIED` in the decision table |
| The dispatcher accepts `decision: "block"` on Stop and SubagentStop only | `VERIFIED` in `claude_hook_protocol.py` |
| The dispatcher has no mode for TaskCompleted and TeammateIdle | `VERIFIED` in `claude_hook_dispatch.py` |
| Another hook's `continue: false` can override a block | `VERIFIED` for TaskCompleted and TeammateIdle |

## Round 1

Proposal: exit 2 with both phrases kept out of stderr stays the default. A gate that cannot keep stderr clean prints block JSON and exits 0. Both seats voted Disagree-and-Commit.

| Priority | Finding | Resolution |
|----------|---------|------------|
| P1 | In a UserPromptSubmit group the dispatcher drops the JSON and exits 2 | Limit added to ADR-035 and `CONTRIBUTING.md` |
| P1 | ADR-066 D6 bans `return 0` in a class 1 failure branch | D6 items 4 and 6 name the exception |
| P1 | A literal JSON sample breaks when the reason holds a quote | Both guides use `json.dumps` |
| P2 | ADR-066 D1, one ADR-035 bullet, and three `CONTRIBUTING.md` lines still allow exit 2 only | Exception named in each place |
| P2 | The JSON form is not portable to Copilot CLI | ADR-035 limits it to a Claude-only gate |

## Round 2

Both seats read the applied text and voted Accept. Each gave the same P2: the dispatcher sentence suggested that a TaskCompleted or TeammateIdle gate can sit in a group. The critic's wording is applied. The critic's second P2, a test bullet that still asked for exit 2 only, is applied too.

| Agent | Position |
|-------|----------|
| architect | Accept |
| critic | Accept |

## Not checked

- Live hook behavior: `NOT RUN`.
- Whether `onFailure: "block"` blocks a UserPromptSubmit exit 2 that Claude Code reads as a missing script. The page does not say.
