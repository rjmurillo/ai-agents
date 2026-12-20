# A per-case gate with a null control cannot judge a noisy replay eval

## Question

Can a held-out past-bug replay eval gate a skill with per-case Pareto verdicts
(block on any case that the skill loses) when the reviewer is a
nondeterministic model and a null-control rerun filters the noise?

## Conventional answer

Yes. skillopt `pair-gate` (`src/claude/skills/skillopt/scripts/_skillopt_gates.py`,
`_verdict`) treats a nondeterministic `sel` split as sound when a byte-identical
incumbent rerun is supplied: null gains are removed, any regression blocks, and
`ACCEPT_PARETO` needs a genuine gain. The skill-bootstrap replay plan
(`.project-toolkit/plans/active/2026-12-12-skill-bootstrap-past-bug-replay-eval-plan.md`,
sections 4.3 and 7.3) sized the gate at 2 trials per sel case on the same
model.

## First-principles position

No, not when many cases sit near a 50% catch rate. A majority vote or a pass
rate on such a case does not settle as trials grow, so each noisy case adds a
fresh chance of a false regression and a false gain. With several of them, a
per-case verdict fails a real lift and accepts a no-op skill at rates that no
affordable trial count fixes.

## Evidence

Surprise: on the 32-pair code-review corpus (11 sel cases, `claude-sonnet-5-5`
via `claude-cli`, rows from 2026-12-12 at `9e5b10e408`), 7 of 11 sel cases gave
mixed results across 4 to 6 identical no-skill trials. Monte Carlo of a no-op
skill (40,000 runs per row, each case a Bernoulli source at its measured rate):

| Trials per sel case | replay_score P(regression) | replay_score P(accept) | pair-gate P(regression) | pair-gate P(ACCEPT_PARETO) |
|---|---|---|---|---|
| 2 | 0.57 | 0.18 | 0.74 | 0.16 |
| 7 | 0.47 | 0.17 | 0.65 | 0.15 |
| 15 | 0.38 | 0.15 | 0.54 | 0.15 |

The measured null-control disagreement at 2 trials was 6 of 11 by rate and
4 of 11 by majority, against the plan's 20% abort line. The same pattern
appears in `decision-agent-receipt-gate-noise-aware` (exact receipt gate
failed 12 of 12 same-agent pairs).

## Decision

The past-bug replay eval does not ship as a per-case gate in skill-bootstrap.
On 2026-12-20 we integrated historical replay with a paired aggregate
gate for model reviews. The unchanged control tied the baseline. The
candidate gained six training catches and lost four held-out catches,
so the gate rejected it. See `evals/skill-bootstrap-replay/README.md`. An aggregate verifier (the ADR-057 floor plus the `compare_noise_aware`
blocks) was tested live on 2026-12-14 (165 calls): it holds false verdicts
near 2% accept and 5% block for a no-op skill, but returns `inconclusive` on
this corpus (5 of 11 stable baselines, 6 needed) and accepts a 0.15 lift only
about half the time at 7 trials per case. See the README section "Aggregate
gate test: results". skillopt `pair-gate` is not changed by this record; its
per-case rule carries the same exposure on a noisy `sel` split.
