# Forced `build` on hard tasks: higher cost, no gain in fixes

2026-12-25. Plan: `PLAN.md`, committed at `0c08fc7d6e` before the first scored run. Refs #7914.

**Registered reading: R above 1.25 and no gain. Acceptance criterion 7 applies: stop lever work and report a fail to the owner.**

## Result

18 hard SWE-bench Verified tasks, 3 repeats, 162 runs, `claude-sonnet-5-5` at high effort, plugin from `4c859547b6` (2026-12-25).

| Arm | Resolved per repeat (of 18) | Total (of 54) | Median tokens per task | Median turns | Dollars |
|---|---|---|---|---|---|
| `base`: no plugin | 4, 3, 3 | 10 | 168,610 | 7 | 6.03 |
| `plug`: plugin, prompt unchanged | 5, 4, 4 | 13 | 221,684 | 8 | 8.38 |
| `forced`: plugin, told to start `build` | 2, 6, 4 | 12 | 355,237 | 10 | 9.89 (52 of 54 runs) |

Dollars are the CLI list price, as data only. The runs used a subscription and had no price limit (owner ruling, 2026-12-25). The rules of this probe use tokens, not dollars.

| Comparison | R (tokens) | Net resolved | One-sided p for a gain |
|---|---|---|---|
| `forced` against `plug` (registered) | 1.60 | -1 of 54 | 0.72 |
| `forced` against `base` | 2.11 | +2 of 54 | 0.38 |
| `plug` against `base` | 1.31 | +3 of 54 | 0.27 |

- With the two timed-out runs at the largest value of their arm, R is 1.65. Both values are above 1.25, so R is decided.
- `Skill` was the first call in 54 of 54 forced runs. No run in the other arms started a skill.
- Two `base` runs matched the network pattern. The adjusted totals are the same: 10, 13, 12.
- The prediction was R between 1.7 and 3.0 and no gain. R came out a little lower than that.

Per-run rows are in `runs.csv`.

## Checks

| Check | Result |
|---|---|
| Correct patches, no model | 18 of 18 pass, before the runs and again in the final container store |
| Test container reachable | 736 of 738 `docker exec` calls returned output, 0 with "no such container". The fault of 2026-12-07 is gone |
| Served model | 162 of 162 only by the pinned model |
| Run status | 160 finished, 2 timeouts (both `forced`, `sympy__sympy-16597`) |
| Tool calls that timed out or went to the background | 6 `base`, 8 `plug`, 6 `forced` |
| Grader errors | 0. The grader marked 1 to 3 tasks per run set as "ambiguous". In the four reports I opened, the tests had run |
| Pushes and commits | None. One pattern match was `git stash push` |

## Uncertainty (computed after the scores, not registered)

- `forced` minus `plug`, resolved: -1.9 points, 95 percent interval -14.8 to 9.3 (bootstrap over tasks). A gain above about 9 points is unlikely. A smaller gain or a real loss stays possible.
- Token ratio per task, median: 1.52, interval 1.24 to 1.97. `forced` cost more on 15 of 17 tasks with full token records.
- The result does not come from the interrupted window. R is 1.73 on the 6 tasks that started first and 1.55 on the 11 tasks run after the restart.

## What this means

- On this kind of task a started `build` is a cost with no visible return. More starts would not make the toolkit better here.
- It agrees with 2026-11-30, when a hook that started `build` on 45 hard tasks resolved 32, against 32 and 30 without a plugin.
- `plug` used 1.31 times the tokens of `base` with no skill started. That cost comes from the plugin being installed.

## Limits

- One skill, one model, one effort, headless bug fixes in public Python projects.
- `build` is also meant to help with commits, PR text, checks and review. This probe measures none of that.
- The tasks are the ones earlier runs failed. Seven of 18 were resolved by no arm in this window, so they carry no information about a gain.
- `pr`, `ship`, `github`, `test` and `analyze` were not forced.

## Deviations

- The window stopped twice. My container setup copied each task image and filled the main disk. The plan's addenda give the changes: disk guard, separate store, `fuse-overlayfs`.
- Grading was started by mistake on 47 of 162 runs. The output was set aside unread, and all 162 were graded from nothing.
- Runs 55 to 162 started more than two hours after run 54.
