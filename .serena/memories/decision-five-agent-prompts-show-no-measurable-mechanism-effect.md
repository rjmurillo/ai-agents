# Five agent prompts show no measurable mechanism effect; only the orchestrator gets a receipt

## Question

ADR-057 Amendment 2026-12-01 item 5 plans schema-2 receipts for the 6 agents at or above the
8-case floor at `53e65aae06` (2026-12-01): code-reviewer, critic, implementer, orchestrator, qa,
and security. Can each of them pass the receipt trust block (`floor.valid`, `probe.passed`,
`oracle.ok`)? Three more agents (analyst, architect, code-simplifier) reached 8 gated cases on
2026-12-08 (#8024, `d64c2c7623`). They are outside the A3 set and were not measured.

## Conventional answer

Yes. The plan priced 4 passes per agent for all 6 and expected one receipt pair each.

## First-principles position

The mechanism probe stages the same plugin root with the `agent` key removed from
`settings.json`. A receipt needs the probe score to drop by more than the noise floor. The floor
is `max(t * s / sqrt(m), 1 / m)` (`_skillopt_trust.py`, `noise_floor`). For agents outside the
security tier, the gate also caps the deciding floor at 0.1 (`FLOOR_MAX`, checked only in
`_noise_aware`, `scripts/validation/skill_rewrite_receipt.py`). So such an agent needs at least
10 gated cases. The security tier (`evals/agents/security/split.json`) skips `_noise_aware` and
uses strict `compare` with 5 runs (line 332), so the cap does not apply to it; its receipt still
needs `probe.passed` (`_trust_findings`). Every agent needs a probe drop above 1/m before any
variance counts. The drop is the
baseline mean minus the probe mean (`mechanism_probe`); the rerun sample enters only the floor.
So a rerun cannot change the drop, and it can only raise the floor above 1/m.

## Evidence

Surprise: none of the 4 agents measured on 2026-12-12 cleared the probe, and 3 of them scored
the same or better with the agent not selected. Only the orchestrator clears it: drop 0.212
against a floor of 0.051, in the `trust` block of
`evals/agent-rewrites/orchestrator/2026-12-10-candidate/receipt.json` (landed in #8107 as
`fa54cf9969`, 2026-12-10).

Passes at `f04b63546a` (2026-12-12), Claude Code 2.1.346, `claude-sonnet-5-5`, judge haiku,
`--ablation none`, the probe screen `skillopt trust probe` with the baseline as both noise
samples (floor = 1/m, its lower bound):

| Agent | Gated m | Runs per case | Probe drop | Floor lower bound |
|---|---|---|---|---|
| code-reviewer | 20 | 3 | -0.033 | 0.050 |
| implementer | 16 | 3 | -0.021 | 0.0625 |
| qa | 15 | 3 | 0.000 | 0.067 |
| security | 11 | 5 | 0.073 | 0.091 |

critic (m = 8) cannot pass the cap at all: its floor is at least 1/8 = 0.125. The 2026-12-11
critic pilot at `0ab1171900` reported a probe drop of 0.0 (PR #8009 body); its aggregates were
not kept.

The 2026-12-12 trust pass gave oracle 1.0 and known-bad 0.0, so the judge path works. Every
pass with kept traces scanned clean (no tool outside the allowed set). The first trust pass of
the stage kept no traces (`evals/agents/ledger.jsonl` line 22), so it was not scanned and was
rerun with `--keep-temp`. Spend for the stage: USD 9.57 over 10 passes; the ledger totals USD
43.35. The baseline (agent selected) runs cost less than the probe runs because the agent
system prompt is cached across runs: 59 of 60 code-reviewer baseline runs read the cache and
created a median of 347 new tokens, against about 12,190 per probe run.

An earlier A3 child's one-run screens (2026-12-06, Claude Code 2.1.337, before the safety
approval, so they count for no receipt) cleared the screen for orchestrator (drop 0.273) and
implementer (drop 0.125 against 0.0625). The 2026-12-12 three-run implementer drop was -0.021,
so that one-run result did not repeat.

Limits: one baseline and one probe sample per agent. Security is the closest: a drop of 4/55
against a floor lower bound of 5/55. A new baseline or probe sample could move its drop, but
buying samples until one clears is fishing, so A3 did not. A null probe says the prompt adds no
measured effect on these cases, not that it adds none on real tasks.

Untested hypothesis: the cases are label-match verdicts that a strong base model answers well
without an agent prompt. The probe-subset baseline means (the metric the drop uses) do not
support a ceiling for most of them: code-reviewer 0.733, implementer 0.646, qa 0.933, security
0.764, so three agents had 0.24 to 0.35 of headroom and the probe arm did not use it. Only qa is
near the ceiling. The hypothesis also does not separate the survivor: the orchestrator cases use
the same `verdict` regex grader on the last message, and its prompt still moves the label. What
the orchestrator cases have that the others lack is not measured.

## Decision

Stop A3 spend after the screen. The rule (buy the rerun and candidate only when the probe drop
clears 1/m) was set after the 2026-12-06 screens and the critic pilot were known. The author
states that the uncommitted campaign runner held the rule before the first 2026-12-12 agent
pass (ledger line 24); no committed artifact proves that order. PR A3 lands the ledger and this
record.

Rejected alternatives:

- More baseline or probe samples: fishing for a pass on the same cases.
- More runs per case: cannot lower the 1/m term of the floor.
- More cases, to raise m (critic needs m of 10 or more): a case change needs a new owner read,
  outside A3.
- A change to the gate's agent scope: an ADR-057 amendment, an owner decision outside A3.

Consequence: `check_skill_rewrite_evidence.py` runs on every PR and gates any change to
`src/claude/agents/<agent>.md` for an agent with a case tree. No passing receipt exists for these
5 agents, so a prompt change to one of them cannot merge today. The block has two kinds:

- Structural, for gated agents outside the security tier at m = 8 or 9: critic, and also analyst,
  architect, and code-simplifier (m = 8 since 2026-12-08). Their floor is at least 1/8 = 0.125,
  above the 0.1 cap, so no sample can pass. Under the current gate, only more cases can unblock
  them.
- Measured, for code-reviewer, implementer, qa, and security: no passing receipt exists now. A new
  sample could move a drop (implementer went from 0.125 at one run on 2026-12-06 to -0.021 at
  three runs on 2026-12-12). This record recommends a case change before any new measurement;
  that is a policy choice, not a gate rule.

## When this stops holding

Re-measure when an agent's cases change (a new owner read), or when a case design isolates the
behavior the prompt adds (for example tool-use or file-change graders in place of label-match
verdicts).
