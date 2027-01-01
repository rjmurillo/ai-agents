# Claims Ledger: ADR-008 and ADR-082 amendments of 2026-12-31

Scope: every factual claim that the 2026-12-31 edits add or change in
`ADR-008-protocol-automation-lifecycle-hooks.md` (Failure Semantics, third
bullet; Design Principles, fail-mode bullet) and
`ADR-082-claude-hook-group-dispatch.md` (Decision item 2; Consequences,
nonblocking-error bullet). Checked on 2026-12-31 in the working tree on top of `b20e5de1b` (2026-12-31).

Hooks reference: <https://code.claude.com/docs/en/hooks>, fetched 2026-12-31.

| # | Claim | Kind | Command or section | Result |
|---|---|---|---|---|
| T1 | Exit 2 from a Stop hook stops Claude from finishing and continues the conversation | quote | Table "Exit code 2 behavior per event", `Stop` row: "Prevents Claude from stopping, continues the conversation" | VERIFIED |
| T2 | Exit 2 from a missing Stop script does not block | quote | "Exit code output", event rules: with blank stdout and `No such file` or `can't open` on stderr "Claude Code assumes a missing script, so exit 2 is a non-blocking error" | VERIFIED |
| T3 | Any other non-zero code from a Stop hook, without valid JSON on stdout, does not block; with valid JSON the fields decide | behavior | `ADR-035-amendment-2026-12-31-claims-ledger.md`, rows H7 and H10: other codes are non-blocking errors, and `onFailure` has no effect on Stop | VERIFIED |
| T4 | The boilerplate for a blocking hook exits 2 on a missing lib; a non-blocking hook exits 0; no live hook exits 2 that way | behavior | `CONTRIBUTING.md`, "Pick the right exit code on bootstrap failure": "Blocking (exit 2): none"; ADR-047 line 100; `grep -rniE 'exit\(2\)\|return 2\b' .claude/hooks --include=*.py` finds none; the critic seat ran all seven live Python hooks without `lib` and each exited 0 | VERIFIED. The old text said every hook exits 2; the refuting seat found no such hook |
| T4a | The dispatcher exits 0 with a stderr warning when it cannot load `lib` | behavior | `.claude/hooks/invoke_dispatch_claude.py`, the `except` around the `claude_hook_dispatch` import: `raise SystemExit(0)`, "Refs #4672" | VERIFIED |
| T5 | The host adds plain stdout to Claude's context on UserPromptSubmit and SessionStart, and not on Stop, SubagentStop, or PreCompact | quote | "Exit code 0": the list names UserPromptSubmit, UserPromptExpansion, SessionStart, and PostModelSwitch | VERIFIED |
| T6 | PreCompact stdout becomes instructions for the compaction summary | quote | Same list: "your stdout becomes instructions for the compaction summary" | VERIFIED |
| T7 | The dispatcher prints joined plain text on the five events | behavior | `.claude/lib/claude_hook_dispatch.py`, module docstring, merge rule 4 | VERIFIED |
| T7a | An advisory Stop group prints one `systemMessage` document | behavior | `claude_hook_dispatch.py`, `_emit_merged_output`; group `plugin-stop-1-reflect_nudge` in `dispatch_groups.json` has `"advisory": true` | VERIFIED. The refuting seat found the gap |
| T7b | A PreToolUse group whose only error is non-blocking still delivers its merged JSON context; the plain-text events lose theirs | behavior | The architect seat ran a `gate` group with one shim that exits 1 and one that adds context: exit 1 with one `additionalContext` document. ADR-035 ledger, row H7, gives the host rule | VERIFIED for the dispatcher; the live host is NOT RUN |
| T8 | The dispatcher's output did not change | behavior | `git diff 95f70af2f -- .claude/lib/claude_hook_dispatch.py` shows docstring and comment lines only | VERIFIED |
| T9 | A policy gate fails closed with exit 2; an advisory hook exits 0 and reports the error | path | ADR-066 D4: class 1 fails closed, class 3 fails open; D2 table: "A class 3 hook exits 0 per D4" | VERIFIED |

## Exit gates

| Gate | Result |
|---|---|
| Claims ledger | VERIFIED: this file |
| Documentation accuracy | VERIFIED: each changed sentence read against T1 to T8 after the panel's fixes |
| Self-consistency | FAILED on the first pass, VERIFIED after the panel's fixes: the architect seat found a conflicting bullet in ADR-082 Consequences and one in ADR-008 line 310. Both now agree with the corrected text |
| Refuting seat | VERIFIED after one pass: an `analyst` seat on the haiku model, 88 seconds. It refuted T4 and part of T7 and could not run git for T8. The ADR text and rows T3, T4, T4a, and T7a changed as a result |
