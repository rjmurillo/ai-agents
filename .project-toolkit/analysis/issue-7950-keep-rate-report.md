# Issue 7950 Keep-Rate Report

Run date: 2026-12-23. The method and the pass rules are in `issue-7950-keep-rate-protocol.md`.

## Result

The workaround count does not go into the Stop hook message. It failed its gate twice. The finder itself improved, and that part ships.

## The hook count: failed

The gate needs at least 20 counted candidates, 60 percent of them real, and 60 percent of the Claude Code ones real.

| Held set, scored once (2026-12-23) | Counted | Real | Claude Code only | Verdict |
|---|---|---|---|---|
| Round 1: drop noise by error text | 35 | 13 (37.1%) | 2 of 8 (25.0%) | fail |
| Round 2: count only errors that name an outside blocker | 40 | 26 (65.0%) | 10 of 18 (55.6%) | fail on Claude Code |

Round 2 scored 21 of 23 on its tune set (2026-12-23). The held set did not repeat that. 8 of its 14 wrong ones involved the agent's own shell slips: 4 a zsh loop variable named `path`, and 4 Bash-only syntax. The error text looks the same as for a missing program or a denied write.

The protocol allows no third round on this corpus. A new attempt needs new sessions.

## The finder: a higher real share, and more real ones listed

This compares the finder on `main` at `ae0544be06` (2026-12-23) with the finder in this change. The fresh candidates come from sources that round 1 did not use: Codex subagent sessions, and Claude Code sessions with `ctx_execute` shell calls read as shell calls. Every fresh candidate that either version lists was labeled.

| Candidates listed, 2026-12-23 | `main` | This change |
|---|---|---|
| Fresh, all | 51 of 135 real (37.8%) | 65 of 124 real (52.4%) |
| Fresh, Claude Code | 33 of 87 real (37.9%) | 40 of 86 real (46.5%) |
| Fresh, Codex | 18 of 48 real (37.5%) | 25 of 38 real (65.8%) |
| Fresh, without the round 2 tune set | 47 of 130 real (36.2%) | 51 of 109 real (46.8%) |

On the fresh candidates the change keeps 43 real workarounds, loses 8, and gains 22 (2026-12-23). Without the round 2 tune set it keeps 39, loses 8, and gains 12, so part of the gain comes from tuned data. The 8 lost are 16 percent of the 51 that `main` lists. The protocol capped a tune step at 10 percent. That cap did not cover this comparison, and the losses stay a known cost. The gain comes from failed checks that could not start, such as `No module named pytest`. The finder on `main` skips those as verdicts.

The last row is the strictest one: the finder was not tuned on any candidate in it.

The fresh comparison was planned after round 2 was scored. It was not part of the registered protocol. After it was scored, review moved the new noise rules out of `is_self_inflicted`, added missing-program wordings (`env`, `sh`, uv, Node), added errored-run verdicts, and made the scan read the end of a long output. All sources together, the finder listed 216 candidates before those changes and 216 after (2026-12-23). One false candidate left and one real one from a round 1 source came in. The table describes the final code.

## Limits

- One judge model, Claude Sonnet, made every label. It saw no filter, score, or gate. No second labeler checked it.
- The judge is not fully consistent. It labeled the zsh `path` slip KEEP in round 1 and DROP in round 2.
- The judge saw the 8 calls after each failure. A success can come later than that, and `main` looks further ahead than this change. Without the leads whose success the judge could not see, the fresh numbers are 50 of 130 (38.5%) on `main` and 64 of 123 (52.0%) here (2026-12-23).
- The labels are not committed, because each one describes a private transcript.
- A pytest collection error that names a missing module counts as a blocker. The labels hold two such cases, one real and one not, so no rule was added.
- All sessions belong to one operator.
- The `ctx_execute` and Codex sessions stand in for the shell calls that the Stop hook reads.
- `~/.claude_personal` was not scanned. REQ-048 names only `~/.claude/projects`.
