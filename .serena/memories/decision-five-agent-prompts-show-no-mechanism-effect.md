# Five agent prompts show no measurable mechanism effect; only the orchestrator gets a receipt

## Question

ADR-057 Amendment 2026-12-01 item 5 plans schema-2 receipts for the 6 agents at or above the
8-case floor: code-reviewer, critic, implementer, orchestrator, qa, and security. Can each of
them pass the receipt trust block (`floor.valid`, `probe.passed`, `oracle.ok`)?

## Conventional answer

Yes. The plan priced 4 passes per agent for all 6 and expected one receipt pair each.

## First-principles position

The mechanism probe stages the same plugin root with the `agent` key removed from
`settings.json`. A receipt needs the probe score to drop by more than the noise floor. The floor
is `max(t * s / sqrt(m), 1 / m)` (`_skillopt_trust.py`, `noise_floor`), and the agent gate caps
it at 0.1 (`FLOOR_MAX`, `scripts/validation/skill_rewrite_receipt.py`). So an agent needs at
least 10 gated cases, and a probe drop above 1/m before any variance counts. The drop is the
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

critic (m = 8) cannot pass the cap at all: its floor is at least 1/8 = 0.125. Its probe drop was
0.0 at `0ab1171900` (2026-12-11).

The 2026-12-12 trust pass gave oracle 1.0 and known-bad 0.0, so the judge path works. Every
pass scanned clean (no tool outside the allowed set). Spend for the 2026-12-12 stage: USD 9.57
over 10 passes; `evals/agents/ledger.jsonl` totals USD 43.35. An earlier A3 child's one-run
screens of the same agents (2026-12-06, before the safety approval, so they count for no
receipt) also showed only the orchestrator clearing the probe.

Limits: one baseline and one probe sample per agent. Security is the closest: a drop of 4/55
against a floor lower bound of 5/55. A new baseline or probe sample could move its drop, but
buying samples until one clears is fishing, so A3 did not. The cases are label-match verdicts that a
strong base model answers well without an agent prompt (baselines 0.81 to 0.96). A null probe
says the prompt adds no measured effect on these cases, not that it adds none on real tasks.

## Decision

Stop A3 spend after the screen. Buy no rerun or candidate pass for an agent whose probe drop does
not clear 1/m; more samples would only fish for a pass. PR A3 lands the ledger and this record.
These 5 agents stay ungated in practice: a gated prompt change to one of them fails closed on the
probe until its cases measure the prompt.

## When this stops holding

Re-measure when an agent's cases change (a new owner read), when its prompt changes, or when a
case design isolates the behavior the prompt adds (for example tool-use or file-change graders in
place of label-match verdicts).
