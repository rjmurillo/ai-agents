# The exact receipt gate blocks an unchanged agent; agents use the noise floor

## Question

The receipt gate (`compare` in `scripts/validation/skill_rewrite_case_stats.py`) blocks a
candidate agent pass that regresses against its baseline. Does a red result mean the agent
regressed?

## Conventional answer

Yes. ADR-057 and ADR-127 decision 7 define the gate with exact rules: no stable case flips,
the after score is not below the baseline, no case flakes above 40 percent, and a case that
fails or is unstable on the baseline passes every after run. ADR-057 keeps the measured noise
floor out of the regression gate.

## First-principles position

For agents at 3 runs per case, no. Agent answers vary run to run. A case that passes 2 of 3
baseline runs is unstable, and the "must pass every after run" rule then fails the gate on the
first after-side miss. With 35 cases, some case misses on almost every pass, so the gate fails
an unchanged agent nearly always. More runs do not help: every extra run is another chance to
miss.

## Evidence

Surprise: `compare` returned FAIL on 12 of 12 ordered same-agent pairs of orchestrator passes
(unchanged `orchestrator.md`; commits `50d3bb4824` on 2026-12-06 and `aa8d78c8d4` on
2026-12-07; 35 cases, 3 runs). A replay of `compare` with each case as a Bernoulli source at its
pooled pass rate gave same-agent PASS 0.0% at 3 runs and 0.0% at 5 runs on both commits.

The replay of `compare_noise_aware` (mean pass-rate drop within the receipt's noise floor, plus
the flip block on cases that passed every baseline run) gave same-agent PASS 86.6% and 90.2%,
and caught the probe pass, a stable case collapsed to 0 of 3, and two stable cases dropped to a
1/3 pass rate at 95% or more. A pooled-class model (stable cases share one rate from their joint
270 or 288 runs) gave 86.9% and 87.2%; per-case Jeffreys rates gave 61% to 62%, a worst case
the 0 failures in 270 stable runs contradict. On the stored passes it passed 4 of 6 forward
pairs. Keeping the 40% flake block blocking would drop same-agent PASS to 47.5% and 49.9%.
The floor is capped at 0.1, and a merge-base security tier keeps the strict gate.

## Decision

ADR-057 Amendment 2026-12-08: agent receipts on the non-security tier use
`compare_noise_aware`. Skills and the agent security tier keep `compare`. The first paid pass
pair after the change is the holdout; a red result on an unchanged agent goes to the owner.

## When this stops holding

Re-measure if the run count, the case count, or the agent's run-to-run variance changes, or if
the holdout pair fails on an unchanged agent.
