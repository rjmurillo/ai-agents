# Forced `build` cost probe: plan, written before any scored run

Written 2026-12-25. This is the forced-fire probe of REQ-4 in `.project-toolkit/specs/SPEC-skill-activation-on-plain-tasks.md`. Refs #7914.

## Owner decision applied

On 2026-12-25 the owner answered yes to: "should the goal change from 'skills start' to 'skills improve the result'?" Description tuning stops. This probe asks what a started skill costs and whether it fixes more bugs on harder tasks.

## Question

On hard bug-fix tasks, does a forced start of `project-toolkit:build` raise the resolved count, and what does it cost in tokens?

## Frozen inputs

| Input | Value |
|---|---|
| Plugin tree | `src/claude` at `4c859547b6ccd20eb8ebcea64b654609835a8d82` (main, fetched 2026-12-25), git tree `caa326d94c1260c5d3142536b13c58c2fcabd176` |
| Client, model, effort | Claude Code 2.1.358, `claude-sonnet-5-5`, `--effort high`, headless. `WebFetch` and `WebSearch` disabled |
| Limits | 2,400 s and $8 per task run, the same in every arm |
| Runner | `run_arm.py`, SHA-256 `08d3dc19d7fd5cfb60eee5bc31b9e5765a20d9fbb5b6ac8c309fd5be5cd325c6`: the file registered for H2 (2026-12-09), which holds the container fix |
| Driver | `drive.py`, SHA-256 `f88a299f9e85aaddd8534dfdcbbc67ddf37213125c4aa31b733be2eb4a75f508`. Adds a prompt prefix per arm, a short list of environment variables (no GitHub or SSH credentials), a disk guard, and removal of the repository copy after the patch is saved |
| Analysis | `analyze.py` `7917b06e53e0edfffb3432925e07f0b87c5411859df6728a61c0cd4b9a57356a`, `scan.py` `3619aa4d0c6cdc69e354c64107eadc310dbea6a54a68c4d1ec4fed00f05231c8`. The scripts are outside the repository |
| Grader | swebench 5.0.2, official harness, Verified test split |

## Tasks

`ids.json`, 18 tasks. Rule: from `hard45` (all tasks labeled 1-4 hours or >4 hours), keep each task that at least one of four graded Sonnet runs from 2026-11 did not resolve (`hard-bare-a`, `hard-bare-b`, `hard-forced-autoplan`, `hard-v2-813acf8a7d`). The other 27 were resolved by all four, so a skill has no room to help there. Seven of the 18 were resolved by none of the four.

The rule uses old scores, so the resolved rate here says nothing about SWE-bench in general. All arms run fresh in one window, so the choice favors no arm.

Oracle, no model: the correct patch of each task is graded on this machine. A task whose correct patch does not pass is dropped from every arm (`dropped.json`), before any scored run is graded.

## Arms

| Arm | Configuration |
|---|---|
| `base` | No plugin |
| `plug` | `--plugin-dir` at the plugin tree. Prompt unchanged |
| `forced` | As `plug`. The prompt starts with the 2026-12-07 sentence: "Before you start, call the Skill tool with skill `project-toolkit:build`." |

3 repeats, 162 task runs, one window. Jobs go task by task and the arm order rotates.

## Measures and rules

- Main comparison: `forced` against `plug`. `forced` against `base` and `plug` against `base` are context.
- Resolved: out of 3 per task. An error, a timeout or an empty patch stays in the denominator as not resolved.
- Gain: the net resolved difference is above 0 and a one-sided sign-flip test over tasks gives p at most 0.05. Loss: the mirror.
- R: median over repeats of the run median tokens per task (input, output, cache read, cache creation), `forced` divided by `plug`. A run with no token record enters once without a value and once at the largest value of its arm. If the two sides of 1.25 differ, R is not decided.
- A forced run counts only when it called `Skill`. If fewer than 90 percent did, the probe is invalid.
- Isolation: the H2 regex over each `Bash` command, plus any read of the benchmark data folder. Raw and adjusted counts are both reported. The gain rule uses the raw count. If the adjusted count reaches a different reading, the result is not decided.
- A run served by another model, or with no model message, moves aside and reruns (once, and at most twice).

| Result | Reading |
|---|---|
| R at most 1.25, no loss | The cost bound holds. Work on activation can go on |
| R above 1.25, gain | The skill helps at a price. Report tokens and dollars per extra resolved task. The owner decides |
| R above 1.25, no gain | Acceptance criterion 7 applies: stop lever work and report a fail to the owner |
| Loss at any R | Stop lever work and report a fail to the owner |

## What this can detect

Simulated with 11 tasks at a 40 percent base rate and 7 at 3 percent: a lift of 20 points per task is found in about 72 percent of windows, 30 points in about 98 percent, 10 points in about 20 percent. So "no gain" rules out a large effect, not a small one.

## Prediction

R between 1.7 and 3.0, and no gain. Prior: a hook that started `build` in 44 of 45 hard tasks resolved 32, against 32 and 30 for two runs without a plugin, at 2.8 to 3.0 times the tokens (2026-11-30, before the container fix).

## Smoke run, not scored

`django__django-12708`, outside the 18, one run per arm: 56,522 tokens (`base`), 129,912 (`plug`), 227,622 (`forced`). In the forced run `Skill` was the first call and 3 of 3 `docker exec` calls returned output. All three were served only by the pinned model.

## Limits known now

One skill, one model, one effort, bug-fix tasks from public Python projects, headless. `build` on a clean export has no GitHub access, so its PR steps cannot run.

## Addendum, 2026-12-25, before any graded result was read

- The correct patch of all 18 tasks passes on this machine. No task is dropped.
- The disk guard stopped the window after 47 of 162 runs, when other work on the machine took free space below 25 GB. Runs already started finished normally. The probe itself uses under 1 GB, so the guard is now 10 GB and the window resumes with the missing 115 runs. Only that number changed in `drive.py`, now SHA-256 `abbbdc38ba71e0e72e07b9af9b9c59dd37ffaa95249e9311d1fc0bc8ba12569c`.
- Grading was started by mistake on the partial set and stopped. Its output was set aside unread, and grading starts again from nothing after run 162.

## Second addendum, 2026-12-25, before any graded result was read

- Correction: the first addendum gives the wrong cause for the disk stop. The probe filled the disk itself. With `--userns=keep-id`, rootless podman writes a full copy of each task image with changed file owners ("creating an ID-mapped copy of layer"), about 2 GB or more per image.
- While podman writes such a copy, other podman commands wait. An agent command in a test container could wait or time out in that period. All arms of a task ran in the same period. The report checks tool timeouts per arm.
- I stopped the driver after 54 finished runs. Nine more runs were in progress or starting. They saved no result and run again from the start.
- The probe now uses its own container store on another disk, and every image copy is made before a run starts. The same store serves the grader. Only the store path changed in `drive.py`, now SHA-256 `a9ce41a2460d3fb630ce743ab18dd2b0b3f37fc3a5392d090fb3954731b1538b`.

## Third addendum, 2026-12-25, before any graded result was read

- The image copies on the other disk took 13 to 19 minutes each. The step stopped at its 2-hour limit with 7 of 18 done.
- The probe's container store now uses `fuse-overlayfs`, which maps file owners without a copy. The container user, mounts and network setting do not change. `drive.py` is now SHA-256 `6db5c7c388d79de5d742dc341fc2839cd3cc9ceab52577526e0d321dc2685330`.
- So the window has a gap of more than two hours between run 54 and run 55. The arms of one task still run next to each other, except `django__django-15629` (8 of 9 runs before the gap) and `django__django-16263` (1 of 9 before it).
