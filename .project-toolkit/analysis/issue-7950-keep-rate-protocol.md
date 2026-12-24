# Issue 7950 Keep-Rate Protocol

Written 2026-12-23, before any candidate in this round was labeled. The split, the rubric, and the pass rule do not change after this commit. A change starts a new round.

## Question

What share of the candidates that `workaround_candidates` lists are real workarounds? The gate is criterion 19 of the script-first spec: at least 60 percent on an unseen set.

## Corpus

Local transcripts of one operator, read on 2026-12-23. A candidate that appears in two transcripts (a resumed session) counts once.

| Set | Source | Dates | Unique candidates on `ae0544be06` (2026-12-23) |
|---|---|---|---|
| Tune | Claude Code main sessions | before 2026-12-18 | 40 |
| Tune | Codex main sessions, converted by `scripts/metrics/convert_codex.py` | 2026-11-14 to 2026-12-17 | 61 |
| Held | Claude Code main sessions | from 2026-12-18 | 4 |
| Held | Claude Code subagent transcripts | all | 14 |
| Held | Codex main sessions, converted | from 2026-12-18 | 99 |

Two limits, stated up front:

- The Stop hook reads Claude Code main sessions only. The Codex and subagent sets stand in for them because the main-session set alone is too small for a verdict. They are reported apart.
- The author of the filters read the 40 Claude Code tune candidates before writing this file. The author has read no held candidate.

## Labels

- The labeler is a separate judge model, Claude Sonnet, as in REQ-048 owner decision D17. It sees the rubric and one redacted packet. It sees no filter, score, split, or gate.
- Each packet holds the failed call, its output, and the next 8 calls.
- The rubric is below, word for word as sent.

## Method

1. Label the tune set. Change the finder against those labels only.
2. Changes only remove candidates. So one labeling of the base held candidates gives the before number and the after number.
3. Each step on the tune set must raise the keep rate and must not lose more than 1 in 10 of the kept candidates in total. Stop after 2 steps in a row with no gain.
4. Commit the finder. Then label the held set once and score it once.

## Pass rule

All three must hold on the held set, with the committed finder:

1. At least 20 candidates survive.
2. At least 60 percent of all survivors are labeled KEEP.
3. At least 60 percent of the Claude Code survivors (main plus subagent) are labeled KEEP.

If any one fails, the count does not ship. The numbers go on the issue.

## Rubric

Each packet holds one failed shell call from an agent session, its error output, and the calls that followed.
Label the event KEEP or DROP. Judge only from the packet.

KEEP when both hold:

1. The failed call hit a problem in something the agent did not write in this session: a process, script, skill, tool, hook, harness, or environment that refused, broke, was blocked by leftover state, lacked a feature, or behaved in a way its interface does not make plain.
2. In the calls shown, the agent then reached the same goal by another route: other arguments, another tool, or an added manual step.

DROP when any holds:

- no-error: the output holds no real error. Examples: help text, a listing, a search that found nothing, an exit code from a trailing probe.
- check-verdict: a test, linter, type checker, build, or policy gate did its job and said no, and ordinary fix work followed.
- own-code: the agent's own inline program, scratch script, or probe file crashed.
- own-slip: the agent guessed a wrong path or name, or made a typo, and corrected it.
- harness: a permission denial, a user rejection, or a harness or model outage.
- unrelated: the later calls do not pursue the goal of the failed call.
- retry: the same call was simply run again.

When the packet leaves you unsure, label DROP.
