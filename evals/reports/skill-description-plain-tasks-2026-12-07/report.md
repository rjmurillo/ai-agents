# Plain-task description probe: result

Result: the rewrite of the `autoplan`, `build`, and `test` descriptions fired 0 of 5. Per the registered reading (`probe-plan.md`), there is no description PR. Refs #7914.

## Method

- Plan committed as `83da8efb3d` at 07:59:18 UTC on 2026-12-07, before the first probe run.
- Tasks: the 5 ids in `probe-plan.md`, one run per task per arm. Claude Code 2.1.337, `claude-sonnet-5-5`, `--effort high`, the package A prompt, $8 budget per run.
- Trees: `src/claude` at main `e166159954` (2026-12-07), and the same tree with the three candidate descriptions from `probe-plan.md`.
- Runner: the package A runner (scratch, not committed) with the container fix. SHA-256 `08d3dc19d7fd5cfb60eee5bc31b9e5765a20d9fbb5b6ac8c309fd5be5cd325c6` (2026-12-07). The fix sets `CONTAINERS_STORAGE_CONF` for the Claude process to a file that pins the rootless podman store. The next registration records the runner hash.
- Graded with swebench 5.0.2.

## Result (2026-12-07)

| Arm | `Skill` before first change | Resolved | Median tokens per task | Median turns | Recorded cost, 5 tasks |
|---|---|---|---|---|---|
| `p2-base` (no plugin) | n/a | 5 of 5 | 55,567 | 3 | $0.19 |
| `p2-toolkit` (main tree) | 0 of 5 | 5 of 5 | 82,160 | 3 | $0.32 |
| `p2-desc3` (three rewritten descriptions) | 0 of 5 | 5 of 5 | 83,284 | 3 | $0.32 |

Tokens per task (input plus output plus cache read plus cache creation, from `modelUsage`):

| Task | `p2-base` | `p2-toolkit` | `p2-desc3` |
|---|---|---|---|
| `astropy__astropy-14365` | 100,387 | 145,282 | 146,802 |
| `astropy__astropy-7606` | 73,705 | 82,160 | 110,631 |
| `django__django-11066` | 54,931 | 82,062 | 82,210 |
| `django__django-11179` | 54,686 | 80,709 | 82,129 |
| `django__django-12262` | 55,567 | 141,785 | 83,284 |

Turns per task, in the order of the table above: `p2-base` 5, 4, 3, 3, 3; `p2-toolkit` 5, 3, 3, 3, 5; `p2-desc3` 5, 4, 3, 3, 3.

Checks on every run:

- Served model: `claude-sonnet-5-5` only, in all 15 runs. No rerun.
- Listing: 87 `project-toolkit` skills listed in all 10 plugin runs. The rewritten `build` text is in the transcript of all 5 `p2-desc3` runs and in none of the others.
- Isolation scan: 0 matches.
- Container fix: 7 runs called `docker exec` (2 base, 3 toolkit, 2 desc3), 11 calls in all. All 11 reached the container. In package A, 0 calls did.

## Reading

- `p2-desc3` at 0 of 5: the rewrite does not fire a skill on these tasks. With the diagnosis probe (one `build` rewrite, 0 of 5), description changes have now fired 0 of 10 runs on this slice.
- `p2-toolkit` at 0 of 5: the working test container did not change activation.
- All three arms resolved 5 of 5. The plugin adds about 27,000 tokens per task at the median over base, with or without the rewrite.

The routing eval was not run: the plan sends the rewrite to it only at 1 of 5 or more.

## Limits

- Five easy tasks, one run each. Five runs rule out only a large effect.
- One rewrite of three descriptions. Other wording was not tested.
- One model, one effort, one client version, headless.
