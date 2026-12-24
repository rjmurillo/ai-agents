# Issue 7950 Keep-Rate Protocol

Written 2026-12-23, before any candidate in this round was labeled. The split, the rubric, and the pass rule do not change after this commit. A change starts a new round.

## Question

What share of the candidates that `workaround_candidates` lists are real workarounds? The gate is criterion 19 of the script-first spec, which issue #7950 repeats: at least 60 percent on an unseen set.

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

# Round 2

Written 2026-12-23, after round 1 failed and before any round 2 candidate was labeled.

## Why a second round

Round 1 removed noise by error text. It scored 30 of 35 on the tune set and 13 of 35 on the held set (2026-12-23), so it failed rules 2 and 3. The wrong survivors were mostly the agent's own slips, whose error text looks like a tool gap.

Round 2 changes what the hook counts. It counts a candidate only when the error names an outside blocker: a missing module or program, a held lock, or a denied write. The report still lists every candidate.

## Corpus

Every round 1 label is now tune data. The new sets hold only candidates that nobody labeled in round 1: failed shell calls whose error names a blocker, that are not a test verdict, and that a later call got past. The id of a candidate is a hash. An id divisible by 3 goes to tune, the rest to held.

| Set | Claude Code main | Claude Code subagent | Codex main | Codex subagent | Total (2026-12-23) |
|---|---|---|---|---|---|
| Tune 2 | 7 | 4 | 4 | 8 | 23 |
| Held 2 | 6 | 12 | 6 | 16 | 40 |

Three limits, stated up front:

- In the Claude Code sessions, a shell script run through the `ctx_execute` tool is read as a shell call. The Stop hook does not read those calls. They stand in for shell calls, as the Codex sessions do.
- The author knows the counts above and has read no packet of either set. In round 1 the author printed one-line excerpts of some failed calls from Claude Code main sessions. A few may be in these sets.
- This is the second look at the question. A pass here is weaker evidence than a first-round pass.

## Method

The judge, the rubric, the packet shape, and the redaction are those of round 1. Label tune 2, settle the finder on tune data, and commit it. Then label held 2 once and score it once. Only the candidates that the committed hook would count are scored.

## Pass rule

The three rules of round 1, on held 2: at least 20 counted, at least 60 percent of them KEEP, and at least 60 percent of the Claude Code ones KEEP. There is no round 3 on this corpus. If a rule fails, the count does not ship.
