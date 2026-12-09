# Pre-registered pass rule, split context fold RoutingEval, 2026-12-08

Written before any after-arm run of the split fold.

- Folded pools: the 6 retargeted `context-gather` and `context-hub-setup` rows (first set, 24 runs) and the 10 independent held-out rows (40 runs). Each query runs once per arm in each of 4 cells: sonnet 5.5 and opus 5.5, default cap and `--char-budget 80000`.
- Before arm: a pick of the old skill (`before_skill`) counts as correct. After arm: a pick of `research` counts as correct.
- Pass: in each folded pool, after >= before - floor(runs / 12). First set: at most 2 runs below. Held-out: at most 3 runs below.
- Controls (`context-optimizer` own rows, `research` own rows, neighbors) do not gate. Their numbers are reported.
- Tuning budget: one tuning round. If a pool fails after it, the eval fails.
