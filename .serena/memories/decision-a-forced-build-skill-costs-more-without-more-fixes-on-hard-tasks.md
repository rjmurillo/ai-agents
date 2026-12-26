# A forced `build` skill costs more without more fixes on hard tasks

## Question

Does a started `build` skill fix more bugs on hard tasks, and what does it cost on
`claude-sonnet-5-5`?

## Conventional answer

Skills help most on hard work, so the problem is that they do not start. The easy tasks of
the 2026-12-07 probe could not show a gain, and its agents could not reach the test container.

## First-principles position

Force the start, use only tasks with room to improve, and count fixes and tokens together.

## Evidence

Surprise: on 18 hard SWE-bench Verified tasks with 3 repeats (2026-12-25, plugin from
`4c859547b6`), forced `build` resolved 12 of 54 at 355,237 median tokens. The same plugin
without the start resolved 13 of 54 at 221,684. The ratio is 1.60. No plugin resolved
10 of 54 at 168,610. The test container worked in this probe.

Limits: one skill, bug fixes only, one model. The interval for the change in fixes is about
-15 to +9 points, so a small gain is not ruled out. `pr`, `ship` and `test` were not forced.

Harness note: rootless podman with `--userns=keep-id` copies every task image and can fill
the disk. A store with `fuse-overlayfs` as mount program avoids the copy.

## Decision

Stop work that only makes skills start more. Method and numbers:
`evals/reports/skill-forced-cost-probe-2026-12-25/report.md`.
