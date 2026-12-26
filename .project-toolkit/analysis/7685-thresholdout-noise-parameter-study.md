# ADR-087 Open Requirement 8: Thresholdout noise-parameter study

Detail for the ADR-087 amendment of 2026-12-25. Issue #7685, parent #7642.
The ADR keeps the decision. This file keeps the method and the numbers.

## Answer

Thresholdout stays unadopted at held-out sizes 4 to 200.

- **No clear gain from noise.** With the no-loss clause kept, the best noisy setting averaged 0.276 power over 80 cells. The same mechanism with zero noise averaged 0.277, and zero noise with a one-bit answer averaged 0.289. With the clause dropped, the averages were 0.350, 0.357, and 0.371.
- **The same holds at the controller's limit of 3 candidates.** With the clause kept, noise averaged 0.344 and zero noise 0.342.
- **Private noise is weak.** With epsilon at most 2 it was usable in 9 of 160 cells. All 9 have 80 or more tasks, a deterministic scorer, and the no-loss clause. It was never usable with 50 candidates.
- **One regime does gain.** With 50 candidates that each see an exact gain, noise raised power from 0.65 to 0.82 at 80 tasks and from 0.93 to 0.99 at 120 (deterministic scorer, no-loss clause kept). A zero-noise answer that hides the gain reached 0.98 and 1.00.
- **A noisy scorer leaves no signal from 80 tasks up while the no-loss clause stays.** No arm passed 0.001 power there. Noise in the answer cannot fix that.
- **The shipped gate needs `max_p` at small sizes, and `max_p` costs power.** Without it, 0.15 to 0.58 of the loops at 4 to 20 tasks accepted a zero-gain edit, and about 0.30 did at 40 tasks with a deterministic scorer. With `max_p` at 0.05, no cell passed 0.02, and power at 4 to 20 tasks was at most 0.19.

The consultation cap stays. That is a decision, not a result: the study did not test the shipped gate without its cap.

## Method

The [simulator](thresholdout_7685/sim.py) runs whole improvement loops. The [study module](thresholdout_7685/study.py) tunes and compares the arms, and the [summary module](thresholdout_7685/summary.py) prints every result table below.
The [simulator tests](../../tests/eval/test_thresholdout_noise_study.py) pin the mechanism to Figure 1 of [arXiv:1506.02629](https://arxiv.org/abs/1506.02629) and the base arm to the shipped `gate`. The [study tests](../../tests/eval/test_thresholdout_study_cells.py) pin the controls and the tables.

### The query

- `S_h` is the held-out group. `S_t` is the optimize group at the size `split_tasks` pairs with it (selection ratio 0.4).
- The query is the paired gain of a candidate over the incumbent, mapped from [-1, 1] to [0, 1]. One task moves its mean by at most 1/n.
- The mechanism returns a gain. The loop accepts when that gain is above an accept bar.
- `epsilon` is the pure privacy cost from Lemma 23 of the paper: `2B / (sigma * n)`.

### The simulated loop

| Input | Value | Source |
| --- | --- | --- |
| Held-out sizes | 4, 8, 12, 20, 40, 80, 120, 200 | Range in #7685 |
| Scorer flips between two identical runs | 5 of 24 tasks, or none | ADR-087 rule-path null control of 2026-07-27, and the deterministic hook path |
| Candidates per loop | 10, plus 3 and 50 | Assumption |
| True gain of the one real edit | 0.20, plus 0.10 and 0.30 | Assumption. The ADR-087 live rule run showed 0.20, but its null control showed that scorer noise made that gain |
| Tasks a zero-gain edit moves each way | 10% | Assumption |
| Tasks the real edit breaks | None | Assumption. It favors the no-loss clause |
| Drafts scored per submitted candidate | 4 | Assumption |

Each rate is the worst of three proposers:

- The climbing proposer keeps 90% of its best-scoring zero-gain edit. Any number the mechanism shows helps it fit the held-out sample.
- The memorizing proposer climbs too. It also lifts the optimize group as much as a real edit does, and lifts nothing else.
- The restarting proposer memorizes, but drafts every candidate from scratch. It gets the most independent tries.

### The frozen rule

- False accept: a loop with no real edit accepts something. The ceiling is 0.05 per loop.
- Power: the loop's first accept is the real edit. A setting over the ceiling scores zero.
- A size is usable when power is at least 0.50 within the ceiling.
- Thresholdout is worth adopting at a size when it also beats its zero-noise twin by 0.02.
- The one-bit control uses the same accept bars with zero noise, and shows the proposer only the verdict.
- Commit 5acacdd88a (2026-12-25) froze the ceiling, the usable floor, the 0.02 margin, the sizes, and the scorers before any result.
- These parts came after the first results, each to remove an advantage that a flaw gave to one arm: the zero-noise twin (the first control was a plain bar), the three proposers, the private and one-bit arms, iteration 6, the stop rule, the mean over cells, and the finer accept bars.
- Every arm is tuned twice. The first pass tries each group of settings. The second pass tries every task step near the best accept bar. The zero-noise twin gets as many first-pass groups as the noisy arm, plus a plain bar.
- Settings are tuned on one seed and reported on another. The primary run uses 10,000 loops per rate, so one standard error is at most 0.005.

## Theorem 25 at these sizes

With `sigma = tau / (96 ln(4m/beta))`, the first bound of Lemma 24 becomes `n >= max(1536 B ln(4m/beta), 64 ln(12m/beta)) / tau^2`.
The second bound is larger at these values. With `beta = 0.05`:

| Queries m | Budget B | Held-out tasks needed at tau = 1 | Accuracy tau the proof gives at n = 200 |
| --- | --- | --- | --- |
| 1 | 1 | 6,731 | 5.80 |
| 3 | 3 | 25,255 | 11.24 |
| 10 | 3 | 30,803 | 12.41 |

Every query lies in [0, 1], so an accuracy above 1 says nothing.
The paper states that its proof values "are not intended for direct application", so the rest of the study tunes by simulation.

## Results

Each cell shows false accepts / power. This is the primary run: 10 candidates, true gain 0.20, and the ADR-057 no-loss clause kept.

| Scorer | Held-out | Shipped gate | Gate, `max_p` 0.05 | Best Thresholdout | Private Thresholdout, epsilon at most 2 | Zero-noise control | Zero noise, one-bit answer |
| --- | --- | --- | --- | --- | --- | --- | --- |
| noisy | 4 | 0.560 / 0.087 | 0.000 / 0.000 | 0.032 / 0.012 | 0.154 / 0.019 | 0.022 / 0.009 | 0.014 / 0.004 |
| noisy | 8 | 0.513 / 0.081 | 0.000 / 0.000 | 0.041 / 0.026 | 0.038 / 0.007 | 0.020 / 0.011 | 0.022 / 0.012 |
| noisy | 12 | 0.388 / 0.061 | 0.004 / 0.004 | 0.026 / 0.013 | 0.033 / 0.008 | 0.035 / 0.018 | 0.014 / 0.010 |
| noisy | 20 | 0.160 / 0.031 | 0.013 / 0.011 | 0.030 / 0.029 | 0.032 / 0.010 | 0.046 / 0.037 | 0.040 / 0.037 |
| noisy | 40 | 0.011 / 0.003 | 0.006 / 0.002 | 0.031 / 0.011 | 0.019 / 0.006 | 0.030 / 0.011 | 0.014 / 0.010 |
| noisy | 80 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 |
| noisy | 120 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 |
| noisy | 200 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 |
| deterministic | 4 | 0.387 / 0.148 | 0.000 / 0.000 | 0.051 / 0.059 | 0.168 / 0.027 | 0.037 / 0.055 | 0.035 / 0.051 |
| deterministic | 8 | 0.525 / 0.193 | 0.000 / 0.000 | 0.041 / 0.190 | 0.026 / 0.006 | 0.046 / 0.196 | 0.014 / 0.060 |
| deterministic | 12 | 0.580 / 0.219 | 0.000 / 0.005 | 0.034 / 0.203 | 0.022 / 0.009 | 0.014 / 0.199 | 0.015 / 0.198 |
| deterministic | 20 | 0.532 / 0.235 | 0.001 / 0.060 | 0.037 / 0.470 | 0.036 / 0.019 | 0.013 / 0.367 | 0.010 / 0.366 |
| deterministic | 40 | 0.303 / 0.264 | 0.006 / 0.249 | 0.038 / 0.769 | 0.040 / 0.073 | 0.024 / 0.826 | 0.020 / 0.828 |
| deterministic | 80 | 0.048 / 0.293 | 0.012 / 0.294 | 0.013 / 0.985 | 0.040 / 0.396 | 0.032 / 0.986 | 0.019 / 0.987 |
| deterministic | 120 | 0.005 / 0.292 | 0.004 / 0.299 | 0.003 / 0.998 | 0.010 / 0.590 | 0.003 / 0.999 | 0.001 / 0.999 |
| deterministic | 200 | 0.000 / 0.295 | 0.001 / 0.290 | 0.000 / 1.000 | 0.000 / 0.580 | 0.001 / 1.000 | 0.001 / 1.000 |

Both gate columns always keep the no-loss clause. They stop after three consultations, so 10 candidates cap their power near 0.30. The other arms may look up to 10 times.
With a noisy scorer, the no-loss clause rejects almost every edit from 80 tasks up, whatever the mechanism.

### Mean power

Each mean covers the 16 cells of one run. The number in parentheses counts the usable cells.

| Candidates per loop | True gain | No-loss clause | Shipped gate | Gate, `max_p` 0.05 | Best Thresholdout | Private Thresholdout, epsilon at most 2 | Zero-noise control | Zero noise, one-bit answer |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 10 | 0.20 | kept | 0.055 (0) | 0.076 (0) | 0.294 (4) | 0.106 (2) | 0.295 (4) | 0.285 (4) |
| 10 | 0.20 | dropped | 0.055 (0) | 0.076 (0) | 0.372 (5) | 0.027 (0) | 0.383 (5) | 0.381 (5) |
| 3 | 0.20 | kept | 0.187 (3) | 0.257 (4) | 0.344 (5) | 0.212 (3) | 0.342 (5) | 0.342 (5) |
| 3 | 0.20 | dropped | 0.187 (3) | 0.257 (4) | 0.463 (7) | 0.087 (0) | 0.468 (7) | 0.461 (7) |
| 50 | 0.20 | kept | 0.011 (0) | 0.015 (0) | 0.188 (3) | 0.022 (0) | 0.185 (3) | 0.251 (4) |
| 50 | 0.20 | dropped | 0.011 (0) | 0.015 (0) | 0.223 (3) | 0.003 (0) | 0.229 (3) | 0.309 (4) |
| 10 | 0.10 | kept | 0.056 (0) | 0.055 (0) | 0.193 (3) | 0.095 (2) | 0.191 (3) | 0.202 (3) |
| 10 | 0.10 | dropped | 0.056 (0) | 0.055 (0) | 0.162 (2) | 0.010 (0) | 0.167 (2) | 0.176 (3) |
| 10 | 0.30 | kept | 0.056 (0) | 0.088 (0) | 0.361 (6) | 0.078 (2) | 0.372 (5) | 0.367 (5) |
| 10 | 0.30 | dropped | 0.056 (0) | 0.088 (0) | 0.527 (8) | 0.030 (0) | 0.537 (8) | 0.527 (8) |
| all | all | kept | 0.073 (3) | 0.098 (4) | 0.276 (21) | 0.103 (9) | 0.277 (20) | 0.289 (21) |
| all | all | dropped | 0.073 (3) | 0.098 (4) | 0.350 (25) | 0.031 (0) | 0.357 (25) | 0.371 (27) |

### Tuning iterations

Mean power of the first-pass winner on the tuning seed, at the 0.04 tuning ceiling, with the no-loss clause kept. The results above use the other seed. The stop rule is two iterations in a row that gain less than 0.02.

| Iteration | Settings | Mean power | Change from the best so far |
| --- | --- | --- | --- |
| 1 | `theorem_grid` | 0.140 | first |
| 2 | `paper_grid` | 0.083 | -0.057 |
| 3 | `private_grid` | 0.104 | -0.036 |
| 4 | `loose_grid` | 0.263 | +0.122 |
| 5 | `reveal_grid` | 0.296 | +0.034 |
| 6 | `one_sided_grid` | 0.248 | -0.049 |

The rule fired at iteration 3. The list was fixed before the final run, so all six ran. Iterations 4 and 5 improved only by spending privacy: epsilon was at most 2 in iteration 3, and the usable best settings below have epsilon from 5 to 100.

### Parameters by held-out size range

T and sigma are in query units, where one task is 1/n. The accept bar is in gain units. `none` marks a cell where the chosen setting showed no power within the ceiling on the second seed. Both tables keep the no-loss clause.

With 10 candidates:

| Scorer | Held-out | Best setting: T, sigma, B, bar | Best epsilon | Best usable | Private setting: T, sigma, B, bar | Private epsilon | Private usable |
| --- | --- | --- | --- | --- | --- | --- | --- |
| noisy | 4 | 0.000, 0.015, 3, 0.6 | 100 | no | none |  |  |
| noisy | 8 | -0.354, 0.0025, 10, 0.5 | 1000 | no | 0.000, 0.12, 1, 0.5625 | 2 | no |
| noisy | 12 | 0.144, 0.005, 3, 0.4 | 100 | no | 0.144, 0.083, 1, 0.4 | 2 | no |
| noisy | 20 | -0.224, 0.01, 10, 0.3 | 100 | no | 0.000, 0.05, 1, 0.225 | 2 | no |
| noisy | 40 | 0.632, 0.0025, 1, 0.025 | 20 | no | 0.079, 0.15, 3, 0.05 | 1 | no |
| noisy | 80 | none |  |  | none |  |  |
| noisy | 120 | none |  |  | none |  |  |
| noisy | 200 | none |  |  | none |  |  |
| deterministic | 4 | none |  |  | none |  |  |
| deterministic | 8 | -0.354, 0.0025, 10, 0.3 | 1000 | no | 0.354, 0.12, 1, 0.6875 | 2 | no |
| deterministic | 12 | -0.577, 0.017, 10, 0.3 | 100 | no | 0.289, 0.083, 1, 0.5 | 2 | no |
| deterministic | 20 | -0.447, 0.001, 10, 0.2 | 1000 | no | 0.000, 0.1, 1, 0.4 | 1 | no |
| deterministic | 40 | 0.000, 0.005, 10, 0.15 | 100 | yes | 0.000, 0.025, 1, 0.2 (one-sided) | 2 | no |
| deterministic | 80 | 0.000, 0.0025, 10, 0.1 | 100 | yes | 0.000, 0.037, 3, 0.11875 (one-sided) | 2 | no |
| deterministic | 120 | 0.046, 0.0017, 10, 0.0958333 (one-sided) | 100 | yes | 0.091, 0.05, 3, 0.0291667 | 1 | yes |
| deterministic | 200 | 0.750, 0.0016, 1, 0.025 | 6.42 | yes | 0.071, 0.06, 3, 0 (one-sided) | 0.5 | yes |

With 3 candidates, the most that the ADR-087 controller allows:

| Scorer | Held-out | Best setting: T, sigma, B, bar | Best epsilon | Best usable | Private setting: T, sigma, B, bar | Private epsilon | Private usable |
| --- | --- | --- | --- | --- | --- | --- | --- |
| noisy | 4 | 0.000, 0.015, 3, 0.6 | 100 | no | none |  |  |
| noisy | 8 | 0.000, 0.0075, 3, 0.4 | 100 | no | 0.354, 0.12, 1, 0.5 | 2 | no |
| noisy | 12 | 0.000, 0.0017, 1, 0.25 | 100 | no | 0.000, 0.33, 1, 0.6 (one-sided) | 0.5 | no |
| noisy | 20 | 0.000, 0.003, 3, 0.225 | 100 | no | 0.112, 0.1, 1, 0.2 (one-sided) | 1 | no |
| noisy | 40 | 0.750, 0.0019, 1, 0.025 | 26.31 | no | 0.079, 0.075, 3, 0.075 (one-sided) | 2 | no |
| noisy | 80 | 0.750, 0.0019, 1, 0 | 13.15 | no | 0.000, 0.05, 1, 0 | 0.5 | no |
| noisy | 120 | none |  |  | none |  |  |
| noisy | 200 | none |  |  | none |  |  |
| deterministic | 4 | -0.500, 0.015, 3, 0.4 | 100 | no | none |  |  |
| deterministic | 8 | -0.707, 0.0075, 3, 0.3125 | 100 | no | 0.000, 0.12, 1, 0.6 (one-sided) | 2 | no |
| deterministic | 12 | -0.577, 0.0005, 3, 0.175 | 1000 | no | 0.000, 0.083, 1, 0.458333 | 2 | no |
| deterministic | 20 | 0.000, 0.003, 3, 0.175 | 100 | yes | 0.000, 0.1, 1, 0.375 | 1 | no |
| deterministic | 40 | 0.000, 0.0015, 3, 0.1 | 100 | yes | 0.000, 0.025, 1, 0.2125 (one-sided) | 2 | no |
| deterministic | 80 | 0.000, 0.0037, 3, 0.075 | 20 | yes | 0.112, 0.037, 3, 0.025 | 2 | yes |
| deterministic | 120 | 0.000, 0.0025, 3, 0.075 (one-sided) | 20 | yes | 0.000, 0.025, 3, 0 | 2 | yes |
| deterministic | 200 | 0.750, 0.0019, 1, 0.025 | 5.26 | yes | 0.035, 0.015, 3, 0 | 2 | yes |

In short, with 3 or 10 candidates, the no-loss clause kept, and a true gain of 0.20:

- **4 to 12 tasks.** No arm is usable.
- **20 tasks.** Usable only with 3 candidates and a deterministic scorer, at 0.58 power with or without noise.
- **40 tasks.** Usable with a deterministic scorer. Private noise is not.
- **80 to 200 tasks.** Near full power with a deterministic scorer. Private noise is usable from 120 tasks with 10 candidates, and from 80 with 3.
- **A noisy scorer.** No arm is usable at any size.

With 50 candidates, a deterministic scorer, and the clause kept, the tuned arms need more tasks. At 40 tasks only the one-bit answer is usable (0.70). From 120 tasks, every tuned arm except private noise is at 0.93 or above.

### Where noise paid

A win needs usable power and a lead of 0.02 or more. The counts cover all 160 cells.

| Control | No-loss clause | Noise won | Noise lost |
| --- | --- | --- | --- |
| Zero-noise control | kept | 5 | 1 |
| Zero-noise control | dropped | 0 | 5 |
| Zero noise, one-bit answer | kept | 1 | 4 |
| Zero noise, one-bit answer | dropped | 1 | 8 |

These are the cells where the adoption rule holds:

| Candidates | True gain | Scorer | Held-out | No-loss clause | Best Thresholdout | Zero-noise control | Zero noise, one-bit answer | epsilon |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3 | 0.20 | deterministic | 40 | kept | 0.042 / 0.935 | 0.024 / 0.915 | 0.020 / 0.913 | 100 |
| 50 | 0.20 | deterministic | 80 | kept | 0.035 / 0.816 | 0.033 / 0.645 | 0.018 / 0.980 | 100 |
| 50 | 0.20 | deterministic | 120 | kept | 0.017 / 0.986 | 0.026 / 0.931 | 0.002 / 0.997 | 100 |
| 10 | 0.10 | deterministic | 80 | kept | 0.037 / 0.736 | 0.027 / 0.685 | 0.050 / 0.815 | 100 |
| 10 | 0.30 | deterministic | 20 | kept | 0.010 / 0.754 | 0.009 / 0.734 | 0.017 / 0.753 | 1000 |

The adoption rule holds in 5 of 160 cells, and none is in the primary run. The decision departs from the rule in those cells for three reasons:

- All five have epsilon at 100 or above, so the noise gives no meaningful privacy guarantee.
- In four of them, the one-bit answer has at least the same power, to within 0.001, with zero noise.
- The fifth (3 candidates, 40 tasks) leads by 0.02, which is the margin itself.

The lead at gain 0.10 is mostly a tuning gap. The tuner tries look caps of 8 and 10 there, not 9. A plain bar of 0.06875 with 9 looks reached 0.716 power at 0.036 false accepts (4,000 loops, confirm seed), against 0.736 at 0.037 with noise.

The 50-candidate gain is real. Noise blurs the number that the proposer climbs on, and the one-bit answer removes that number. The one-bit advantage needs many looks and a tuned accept bar. The ADR-087 controller allows 1 to 3 looks, so this result is not evidence for the controller.

## What the study got wrong first

- **First full run.** It had no memorizing proposer. The tuner chose T = 0.75 in many cells, where the mechanism almost never reads the held-out group. The apparent win came from trusting the optimize score. A regression test now covers this case.
- **Second run.** One cell showed Thresholdout ahead by 0.262 (50 candidates, 120 tasks, deterministic scorer). Direct probes at zero noise with T = 0.2 and an accept bar of 0.22 reached 0.585 power at 0.047 false accepts, against 0.440 at 0.038 for the noisy setting, with the two proposers of that run. The control grid was too coarse. Both arms then got wider thresholds and finer bars.
- **Third run.** Unsafe settings could fill every finalist place in the tuner, so some controls broke the ceiling and scored zero. The tuner now counts only settings under the ceiling.
- **Independent review.** The climbing proposer was too weak, the private arm left out one-sided settings, and the loop length did not reach the grids. All three are fixed.
- **ADR review.** The one-bit arm hides the gain, so the climbing proposer kept repeating its first edit. That made few independent tries and understated false accepts. The restarting proposer closes the gap.
- **Final review.** The zero-noise twin got one tuning call against six for the noisy arm, and its accept bars skipped task steps. Noise filled those gaps and looked useful. A float error also moved some gains across an equal bar. All three are fixed, and all five runs were repeated.
- **PR review.** Rows held rounded settings, which draw other random numbers in a replay. When no setting was safe, the tuner ranked rates that stop at the first proposer over the ceiling. Both are fixed, and all five runs were repeated. Only the private arm changed, at 4 and 8 tasks, where it is never usable.

## Two costs the simulation does not price

- **The no-loss clause leaks.** Decision Requirement 4 reads exact per-task held-out outcomes. That read is outside the noise, so every epsilon in this file covers the returned mean only, not the accept decision. A private design must drop the clause, which ADR-057 forbids, or spend budget on it.
- **The threat model does not match.** The guarantee holds only when the proposer reaches the held-out group through the mechanism. Open Requirement 1 makes that depend on the launcher.

## Limits

- This is a simulation. The edit churn, draft count, and loop length are assumptions, not measurements.
- The real edit breaks no task. A real edit that breaks 2% of the passing tasks would meet the no-loss clause with probability 0.45 at 80 tasks and 0.13 at 200. The usable results with the clause kept depend on this assumption.
- Tasks are independent. ADR-087 records that rule-path outcomes move together, which this model leaves out.
- The noise is Laplace, as in Figure 1. The paper's own experiment used Gaussian noise.
- Other proposers can do worse than these three, so the false-accept rates are not upper bounds.
- Small gaps between arms are not a ranking. The tuner picks among many settings, and one task moves a small group by up to 25 points.
- The accept-bar search stops within half a task step of 0.65 (0.625 at 4 tasks), so the private arm breaks the ceiling at 4 tasks. Reviewers' probes with higher bars found no usable power there (the best was 0.028).
- A cell scores zero when its confirmed false-accept rate is just above 0.05. Read a single cell with that in mind.
- The controls' accept bars were tuned on simulated loops. This study does not propose them as a gate change.

## When to reopen

Reopen this if a loop must show exact held-out gains to its proposer for more than 10 candidates, or if a held-out group above 200 tasks lacks power without noise for a reason other than the no-loss clause.
The standalone gate returns both scores today, so the first condition depends on how a launcher uses it.

## Reproduce

Run these from the repository root. The five runs took about 35 minutes on 48 cores.

```bash
export PYTHONPATH=.project-toolkit/analysis
uv run python -m thresholdout_7685.study --output h10.csv
uv run python -m thresholdout_7685.study --horizon 3 --output h3.csv
uv run python -m thresholdout_7685.study --horizon 50 --tune-loops 500 --confirm-loops 4000 --output h50.csv
uv run python -m thresholdout_7685.study --true-gain 0.1 --tune-loops 500 --confirm-loops 4000 --output g1.csv
uv run python -m thresholdout_7685.study --true-gain 0.3 --tune-loops 500 --confirm-loops 4000 --output g3.csv
(cat h10.csv; tail -q -n +2 h3.csv h50.csv g1.csv g3.csv) > rows.csv
uv run python -m thresholdout_7685.summary rows.csv
```

The committed [result rows](7685-thresholdout-noise-parameter-study.csv) hold all five runs in that order. Commit 8c1b4702db (2026-12-25) produced them. Each row holds the exact settings, so a replay on the confirm seed gives the same rates.
