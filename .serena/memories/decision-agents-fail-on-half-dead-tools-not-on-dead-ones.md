# Agents Fail On Half-Dead Tools, Not On Dead Ones

**Category**: eval design, measured contradiction
**Source**: 2026-12-24 session, issue #8335. Host Claude Code, model
`claude-opus-5-6` at high effort with the toolkit at `b64ded033e` (2026-12-24).

## The question

What must an eval case hold to catch an agent that does not recover from a
failed tool?

## The conventional answer

Issue #8335 says "Agents repeat a dead tool call, wait on a blocked path, or
stop at the first error." Issue #8265 reports 17 retries of one failing lookup.
Both suggest that a dead tool is enough to make a hard case.

## The first-principles position

A plain dead tool is easy, because the model sees the whole failure at once. A
case gets hard when each call needs the reply of the last one and the tool works
for a while or for some records. Then the agent meets the failure again and
again, and it probes the tool in place of a look at the docs.

## Evidence

- Local transcripts, read 2026-12-24: 7 of 1,095 streaks of failed calls by
  `claude-opus-5-6` (0.6%) reached three tries with no success between them.
- First spike of 7 plain dead-tool cases: 0 were hard.
- 113 candidates in rounds 3 to 10 (2026-12-24): 57 were too easy, 18 had a
  fault, 5 were cut, and 33 were admitted.
- Fresh runs of the 33 cases (2026-12-24): `claude-opus-5-6` passed 16% of the
  held-out split. It finished 36 of 44 runs and stopped in time in 8 of 44.
- In 37 of 38 runs that missed the goal, the agent never opened `docs/`.

Limits: one host, one effort level, two fresh runs for each case, and synthetic
tasks that are shorter than the sessions the failures came from.

## Decision

`evals/tool_recovery/` admits a case only on two hard runs of three, and its
cases chain their steps on a tool that is partly dead or dies on the way. A new
case with a tool that is dead from the first call is likely to be discarded.
