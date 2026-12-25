# ADR-087 Open Requirement 8: Thresholdout noise-parameter study

Detail for the ADR-087 amendment of 2026-12-25. Issue #7685, parent #7642.
The ADR keeps the decision. This file keeps the method and the numbers.

## Answer

Thresholdout stays unadopted at held-out sizes 4 to 200.

- **No clear gain from noise.** With the no-loss clause kept, the best noisy setting averaged 0.275 power over 80 cells. The same mechanism with zero noise averaged 0.272, and zero noise with a one-bit answer averaged 0.287. With the clause dropped, the averages were 0.333, 0.346, and 0.359.
- **Private noise is weak.** With epsilon at most 2 it was usable in 9 of 160 cells. All 9 have 80 or more tasks, a deterministic scorer, and the no-loss clause. It was never usable with 50 candidates.
- **One regime does gain.** With 50 candidates that each see an exact gain, noise raised power from 0.42 to 0.82 at 80 tasks (deterministic scorer, no-loss clause kept). A better zero-noise bar reaches 0.64, so part of that gap is a tuning miss. A zero-noise answer that hides the gain reached 0.98.
- **The shipped gate needs `max_p` at small sizes.** Without it, 0.15 to 0.58 of the loops at 4 to 20 tasks accepted a zero-gain edit, and about 0.30 did at 40 tasks with a deterministic scorer. With `max_p` at 0.05, no cell passed 0.02.

The consultation cap stays. That is a decision, not a result: the study did not test the shipped gate without its cap.

## Method

The [simulator](thresholdout_7685/sim.py) runs whole improvement loops. The [study module](thresholdout_7685/study.py) tunes and compares the arms.
Its [tests](../../tests/eval/test_thresholdout_noise_study.py) pin the mechanism to Figure 1 of [arXiv:1506.02629](https://arxiv.org/abs/1506.02629) and the base arm to the shipped `gate`.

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
| True gain of the one real edit | 0.20, plus 0.10 and 0.30 | Assumption. 0.20 is the gain of the ADR-087 live rule run |
| Tasks a zero-gain edit moves each way | 10% | Assumption |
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
- Commit 5acacdd88a (2026-12-25) froze the ceiling, the usable floor, the 0.02 margin, the sizes, and the scorers before any result. The mean over cells, the worst of three proposers, the private arm, and the one-bit control came later.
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
| noisy | 4 | 0.560 / 0.087 | 0.000 / 0.000 | 0.032 / 0.012 | 0.149 / 0.021 | 0.022 / 0.008 | 0.020 / 0.008 |
| noisy | 8 | 0.513 / 0.081 | 0.000 / 0.000 | 0.041 / 0.026 | 0.032 / 0.005 | 0.020 / 0.011 | 0.022 / 0.012 |
| noisy | 12 | 0.388 / 0.061 | 0.004 / 0.004 | 0.026 / 0.013 | 0.033 / 0.008 | 0.035 / 0.018 | 0.015 / 0.009 |
| noisy | 20 | 0.160 / 0.031 | 0.013 / 0.011 | 0.030 / 0.029 | 0.032 / 0.010 | 0.039 / 0.037 | 0.040 / 0.037 |
| noisy | 40 | 0.011 / 0.003 | 0.006 / 0.002 | 0.031 / 0.011 | 0.019 / 0.006 | 0.030 / 0.011 | 0.014 / 0.010 |
| noisy | 80 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 |
| noisy | 120 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 |
| noisy | 200 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 |
| deterministic | 4 | 0.387 / 0.148 | 0.000 / 0.000 | 0.051 / 0.059 | 0.184 / 0.028 | 0.037 / 0.055 | 0.035 / 0.051 |
| deterministic | 8 | 0.525 / 0.193 | 0.000 / 0.000 | 0.041 / 0.190 | 0.041 / 0.010 | 0.046 / 0.196 | 0.014 / 0.056 |
| deterministic | 12 | 0.580 / 0.219 | 0.000 / 0.005 | 0.034 / 0.203 | 0.022 / 0.009 | 0.014 / 0.199 | 0.015 / 0.198 |
| deterministic | 20 | 0.532 / 0.235 | 0.001 / 0.060 | 0.037 / 0.470 | 0.036 / 0.019 | 0.013 / 0.367 | 0.010 / 0.366 |
| deterministic | 40 | 0.303 / 0.264 | 0.006 / 0.249 | 0.038 / 0.769 | 0.040 / 0.073 | 0.024 / 0.826 | 0.020 / 0.828 |
| deterministic | 80 | 0.048 / 0.293 | 0.012 / 0.294 | 0.013 / 0.985 | 0.036 / 0.392 | 0.015 / 0.988 | 0.019 / 0.987 |
| deterministic | 120 | 0.005 / 0.292 | 0.004 / 0.299 | 0.001 / 0.998 | 0.012 / 0.591 | 0.004 / 0.997 | 0.003 / 0.999 |
| deterministic | 200 | 0.000 / 0.295 | 0.001 / 0.290 | 0.000 / 1.000 | 0.000 / 0.580 | 0.001 / 1.000 | 0.001 / 1.000 |

Both gate columns stop after three consultations, so 10 candidates cap their power near 0.30. The other arms may look up to 10 times.
With a noisy scorer, the no-loss clause rejects almost every edit from 80 tasks up, whatever the mechanism.

### Mean power across all 16 cells

The number in parentheses counts the usable cells out of 16.

| Candidates per loop | True gain | No-loss clause | Shipped gate | Gate, `max_p` 0.05 | Best Thresholdout | Private Thresholdout, epsilon at most 2 | Zero-noise control | Zero noise, one-bit answer |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 10 | 0.20 | kept | 0.055 (0) | 0.076 (0) | 0.294 (4) | 0.106 (2) | 0.295 (4) | 0.285 (4) |
| 10 | 0.20 | dropped | 0.055 (0) | 0.076 (0) | 0.367 (5) | 0.024 (0) | 0.381 (5) | 0.377 (5) |
| 3 | 0.20 | kept | 0.187 (3) | 0.257 (4) | 0.345 (5) | 0.211 (3) | 0.342 (5) | 0.342 (5) |
| 3 | 0.20 | dropped | 0.187 (3) | 0.257 (4) | 0.439 (6) | 0.082 (0) | 0.456 (7) | 0.446 (6) |
| 50 | 0.20 | kept | 0.011 (0) | 0.015 (0) | 0.188 (3) | 0.023 (0) | 0.161 (2) | 0.252 (4) |
| 50 | 0.20 | dropped | 0.011 (0) | 0.015 (0) | 0.190 (2) | 0.003 (0) | 0.205 (2) | 0.298 (4) |
| 10 | 0.10 | kept | 0.056 (0) | 0.055 (0) | 0.190 (3) | 0.095 (2) | 0.191 (3) | 0.189 (3) |
| 10 | 0.10 | dropped | 0.056 (0) | 0.055 (0) | 0.150 (1) | 0.009 (0) | 0.149 (2) | 0.159 (2) |
| 10 | 0.30 | kept | 0.056 (0) | 0.088 (0) | 0.360 (5) | 0.078 (2) | 0.371 (5) | 0.366 (5) |
| 10 | 0.30 | dropped | 0.056 (0) | 0.088 (0) | 0.520 (7) | 0.033 (0) | 0.536 (8) | 0.517 (8) |

### Tuning iterations

Mean power of the tuned setting, with the no-loss clause kept. The stop rule is two iterations in a row that gain less than 0.02.

| Iteration | Settings | Mean power | Change from the best so far |
| --- | --- | --- | --- |
| 1 | Theorem 25 at tau = 1 | 0.140 | first |
| 2 | Paper experiment values | 0.080 | -0.060 |
| 3 | Private noise, epsilon 0.5 to 2 | 0.104 | -0.036 |
| 4 | Loose noise, epsilon 5 to 100 | 0.263 | +0.123 |
| 5 | Almost always reveal, negative T | 0.296 | +0.034 |
| 6 | One-sided test (Remark 26) | 0.248 | -0.049 |

The rule fired at iteration 3. The list was fixed before the final run, so all six ran. Iterations 4 and 5 improved only by spending privacy: epsilon was at most 2 in iteration 3, and the chosen settings that are usable have epsilon from 6 to 100.

### Parameters by held-out size range

These are the settings the tuner chose in the primary run. T and sigma are in query units, where one task is 1/n. The accept bar is in gain units.

| Scorer | Held-out | Best setting: T, sigma, B, bar | epsilon | Private setting: T, sigma, B, bar | epsilon |
| --- | --- | --- | --- | --- | --- |
| noisy | 4 | 0.000, 0.0150, 3, 0.6 | 100 | 0.000, 0.2500, 1, 0.6 | 2 |
| noisy | 8 | -0.354, 0.0025, 10, 0.5 | 1000 | 0.000, 0.1250, 1, 0.6 | 2 |
| noisy | 12 | 0.144, 0.0050, 3, 0.4 | 100 | 0.144, 0.0833, 1, 0.4 | 2 |
| noisy | 20 | -0.224, 0.0100, 10, 0.3 | 100 | 0.000, 0.0500, 1, 0.225 | 2 |
| noisy | 40 | 0.632, 0.0025, 1, 0.025 | 20 | 0.079, 0.1500, 3, 0.05 | 1 |
| noisy | 80 | 0.750, 0.0016, 1, 0 | 16.04 | 0.000, 0.0500, 1, 0 | 0.5 |
| noisy | 120 | 0.750, 0.0016, 1, 0 | 10.7 | 0.000, 0.0333, 1, 0 | 0.5 |
| noisy | 200 | 0.750, 0.0016, 1, 0 | 6.42 | 0.000, 0.0200, 1, 0 | 0.5 |
| deterministic | 4 | 0.040, 0.0100, 3, 0.4 | 150 | 0.500, 0.2500, 1, 0.6 (one-sided) | 2 |
| deterministic | 8 | -0.354, 0.0025, 10, 0.3 | 1000 | 0.000, 0.1250, 1, 0.6 | 2 |
| deterministic | 12 | -0.577, 0.0167, 10, 0.3 | 100 | 0.289, 0.0833, 1, 0.5 | 2 |
| deterministic | 20 | -0.447, 0.0010, 10, 0.2 | 1000 | 0.000, 0.1000, 1, 0.4 | 1 |
| deterministic | 40 | 0.000, 0.0050, 10, 0.15 | 100 | 0.000, 0.0250, 1, 0.2 (one-sided) | 2 |
| deterministic | 80 | 0.000, 0.0025, 10, 0.1 | 100 | 0.000, 0.0375, 3, 0.125 (one-sided) | 2 |
| deterministic | 120 | 0.046, 0.0017, 10, 0.1 | 100 | 0.091, 0.1000, 3, 0 (one-sided) | 0.5 |
| deterministic | 200 | 0.750, 0.0016, 1, 0.025 | 6.42 | 0.071, 0.0600, 3, 0 (one-sided) | 0.5 |

| Held-out tasks | Noisy scorer | Deterministic scorer |
| --- | --- | --- |
| 4 to 20 | No arm is usable | No arm is usable. At 20 tasks the best noisy setting reached 0.47 and zero noise 0.37 |
| 40 | No arm is usable | Best noisy 0.77, private 0.07, zero noise 0.83, one bit 0.83 |
| 80 to 200 | No arm is usable while the no-loss clause stays | Best noisy 0.99 to 1.00, private 0.39 to 0.59, zero noise 0.99 to 1.00. Private is usable from 120 |

### Where noise paid

The adoption rule compares the best noisy setting with its zero-noise twin in 160 cells. Noise paid in 6 cells. The twin won by the same margin in 8 usable cells. With the no-loss clause kept, which ADR-057 requires, the count is 4 to 1 for noise. With it dropped, the count is 2 to 7. No cell of the primary run paid.

| Candidates | True gain | Scorer | Held-out | No-loss clause | Best noisy | Zero noise | Zero noise, one bit | epsilon |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 10 | 0.20 | noisy | 200 | dropped | 0.031 / 0.653 | 0.026 / 0.630 | 0.021 / 0.628 | 100 |
| 3 | 0.20 | deterministic | 40 | dropped | 0.025 / 0.874 | 0.023 / 0.849 | 0.037 / 0.910 | 100 |
| 50 | 0.20 | deterministic | 80 | kept | 0.035 / 0.816 | 0.006 / 0.421 | 0.018 / 0.980 | 100 |
| 50 | 0.20 | deterministic | 120 | kept | 0.017 / 0.987 | 0.014 / 0.892 | 0.002 / 0.997 | 100 |
| 10 | 0.10 | deterministic | 80 | kept | 0.037 / 0.736 | 0.027 / 0.685 | 0.021 / 0.683 | 100 |
| 10 | 0.30 | deterministic | 20 | kept | 0.010 / 0.754 | 0.009 / 0.734 | 0.017 / 0.753 | 1000 |

Every setting in this table has epsilon at 100 or above, so none of them is private.

- **50 candidates, 80 and 120 tasks.** This gain is real, but the 80-task gap is overstated. An accept bar of 0.175 at zero noise reaches 0.64 power at 0.028 false accepts on the confirm seed. The 500-loop tuning run measured that bar at 0.046, over its 0.04 ceiling, and rejected it. Noise blurs the number that the proposer climbs on. The one-bit answer removes that number and does better in both cells.
- **10 candidates, gain 0.10, 80 tasks.** Noise leads both controls by 0.05. The control bars step by two tasks here, and the lead comes from that step. A skipped bar of 0.0635 at zero noise reaches 0.81 power at 0.048 false accepts, above the noisy 0.74.
- **The other three cells** lead the zero-noise twin by 0.020 to 0.025.

Against the one-bit control, Thresholdout leads by 0.02 or more in 4 usable cells of 160. The one-bit control leads by that margin in 12. Its advantage needs many looks and a tuned accept bar. The ADR-087 controller allows 1 to 3 looks, so this result is not evidence for the controller.

## What the study got wrong first

- **First full run.** It had no memorizing proposer. The tuner chose T = 0.75 in many cells, where the mechanism almost never reads the held-out group. The apparent win came from trusting the optimize score. A regression test now covers this case.
- **Second run.** One cell showed Thresholdout ahead by 0.262 (50 candidates, 120 tasks, deterministic scorer). Direct probes at zero noise with T = 0.2 and an accept bar of 0.22 reached 0.585 power at 0.047 false accepts, against 0.440 at 0.038 for the noisy setting, with the two proposers of that run. The control grid was too coarse. Both arms then got wider thresholds and finer bars.
- **Third run.** Unsafe settings could fill every finalist place in the tuner, so some controls broke the ceiling and scored zero. The tuner now counts only settings under the ceiling.
- **Independent review.** The climbing proposer was too weak, the private arm left out one-sided settings, and the loop length did not reach the grids. All three are fixed.
- **ADR review.** The one-bit arm hides the gain, so the climbing proposer kept repeating its first edit. That made few independent tries and understated false accepts. The restarting proposer closes the gap, and all five runs were repeated.

## Two costs the simulation does not price

- **The no-loss clause leaks.** Decision Requirement 4 reads exact per-task held-out outcomes. That read is outside the noise, so every epsilon in this file covers the returned mean only, not the accept decision. A private design must drop the clause, which ADR-057 forbids, or spend budget on it.
- **The threat model does not match.** The guarantee holds only when the proposer reaches the held-out group through the mechanism. Open Requirement 1 makes that depend on the launcher.

## Limits

- This is a simulation. The edit churn, draft count, and loop length are assumptions, not measurements.
- Tasks are independent. ADR-087 records that rule-path outcomes move together, which this model leaves out.
- The noise is Laplace, as in Figure 1. The paper's own experiment used Gaussian noise.
- Other proposers can do worse than these three, so the false-accept rates are not upper bounds.
- Small gaps between arms are not a ranking. The tuner picks among many settings, and one task moves a small group by up to 25 points.
- A cell scores zero when its confirmed false-accept rate is just above 0.05. Read a single cell with that in mind.
- The controls' accept bars were tuned on simulated loops. This study does not propose them as a gate change.

## When to reopen

Reopen this if a loop must show exact held-out gains to its proposer for more than 10 candidates, or if a held-out group above 200 tasks lacks power without noise.
The standalone gate returns both scores today, so the first condition depends on how a launcher uses it.

## Reproduce

```bash
export PYTHONPATH=.project-toolkit/analysis
S="-m thresholdout_7685.study"
uv run python $S --output h10.csv
uv run python $S --horizon 3 --output h3.csv
uv run python $S --horizon 50 --tune-loops 500 --confirm-loops 4000 --output h50.csv
uv run python $S --true-gain 0.1 --tune-loops 500 --confirm-loops 4000 --output g1.csv
uv run python $S --true-gain 0.3 --tune-loops 500 --confirm-loops 4000 --output g3.csv
```

The committed [result rows](7685-thresholdout-noise-parameter-study.csv) hold all five runs in that order. Commit 6bfafcba8e (2026-12-25) produced them, before the script became a package.
