# ADR Debate Log 3: Gates on Events With the Missing-Script Exception (ADR-035)

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: [ADR-035-amendment-2026-12-31-debate-log-2.md](ADR-035-amendment-2026-12-31-debate-log-2.md), closed by consensus
- **Outcome**: Consensus. 1 Accept, 1 Disagree-and-Commit, 0 Block
- **Final Status**: unchanged. ADR-035 stays `accepted`
- **Date and base**: 2026-12-31, on `000a3194b` (2026-12-31)

The panel is the reduced one, architect and critic. The edits change prose only. No hook, script, or exit code changes.

## Why a third debate

ADR-035 told a gate on Stop, SubagentStop, TaskCompleted, TeammateIdle, and a plugin's UserPromptSubmit to exit 0 with block JSON.
The same ADR says that a class 1 gate must exit 2 on its own error. A gate author could not follow both.

## Claims

An analyst seat checked these claims against the [hooks reference](https://code.claude.com/docs/en/hooks), read 2026-12-31, and the repository.

| Claim | Result |
|-------|--------|
| The exception needs blank stdout plus `No such file` or `can't open` on stderr, in any letter case | `VERIFIED` |
| The page suggests block JSON at exit 0 for a gate that must print such text | `VERIFIED` |
| Exit 2 blocks also when stdout holds block JSON | `VERIFIED` in general. For these events it is an inference |
| At exit 0, a stray line around the JSON lets the action proceed | `VERIFIED` by inference. The page does not say it in those words |
| A class 1 gate must exit 2 on its own error | `VERIFIED` in ADR-035 and ADR-066 |

The seats checked two more facts. The page says to choose one approach per hook.
`claude_hook_dispatch.py` moves the JSON of an exit-2 hook to stderr in a `gate_all` group.

## Round 1

Proposal: print block JSON and also exit 2. Both seats voted Block.

| Priority | Finding | Resolution |
|----------|---------|------------|
| P1 | Behind the `gate_all` dispatcher, stdout is blank again, so the exception applies and the gate does not block | Proposal dropped |
| P1 | The proposal contradicts "Do not print both" in the same ADR | Proposal dropped |
| P1 | `CONTRIBUTING.md` still gave the exit 0 advice | Changed in the same commit |

A second proposal gave examples of a "security-sensitive" skill in ADR-040. The seats disagreed on whether that changes the scope of the rule, so it is withdrawn. ADR-040 does not change, and the term stays undefined.

## Round 2

New text: the gate exits 2 and keeps both phrases out of stderr.

| Priority | Finding | Resolution |
|----------|---------|------------|
| P1 | The gate sample and step 6 in `CONTRIBUTING.md` print the exception message, which can hold a phrase | The sample prints the type only, and a test checks it |
| P2 | The match covers all stderr of the hook process, and it ignores letter case | Added to ADR-035 |
| P2 | Claude Code ends the turn after eight Stop blocks in a row | Added to ADR-035 |
| P2 | The dispatcher itself prints exception messages to stderr | Not changed. The only plugin Stop group is advisory, so no gate is exposed on 2026-12-31 |

| Agent | Position |
|-------|----------|
| architect | Accept |
| critic | Disagree-and-Commit, with the P1 fixed in the same commit |

The critic supplied the P2 wording for letter case and stderr. The seats did not vote again on the applied P1 and P2 text.

## Not checked

- Live hook behavior: `NOT RUN`.
