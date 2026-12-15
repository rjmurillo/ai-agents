---
type: metrics
id: gate-latency-w8-stages
title: Stage and gate times of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: measured
---

# Stage and gate times of the paired pre-push runs for workstream W8

The method is in `gate-latency-w8.md` and the results for the whole hook are
in `gate-latency-w8-results.md`. This file has the time of each stage of the
hook, before and after, and the time of each gate inside the
`pre-pr-validation` stage. Arm A is `origin/main` at `b22a41ed3a` and arm B is
this branch at `6f3fa5007e`. Every run was made on 2026-12-15.

## Stages of the hook

A stage is one lefthook job. Each figure is the p50 of that job over the kept
runs of the sample, from the reports in `gate-latency-w8/`.

How to read the tables:

- **Share.** The share is of the sum of the stage medians. That sum is above
  the wall clock of the hook, because the hook has two groups whose jobs run
  at the same time. The last row of each table gives the wall clock.
- **Where the time went.** In the warm `python` sample `pre-pr-validation`
  went from 148.0 s to 30.1 s. No other stage changed by more than 3.3 s.
- **What holds the time in arm B.** `pre-pr-validation` with 30.1 s and
  `python-unreachable-statements` with 17.7 s. The two run at the same time.
- **`security-scan` is slower in arm B.** It scans the files of the pushed
  range. Arm A pushes one changed file, and arm B pushes that file and the
  whole W8 change. The method names this difference between the arms.
- **`workflows` class.** `pre-pr-validation` takes longer than in the other
  classes in both arms. One gate holds the difference: Citation Freshness
  (reverse pass) took 47.4 s in arm A and 49.8 s in arm B at the median of the 5 kept pairs of 2026-12-15,
  against 21.1 s and 22.8 s in the warm `python` sample. It reads every
  citation that points into a changed file, so its time follows the file
  that the fixture changes, here `.github/workflows/pytest.yml`. The record is
  `gate-latency-w8/pre-pr-gate-medians-workflows-warm.json`.

| Stage, `python`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 148.0 | 81% | 30.1 | 43% |
| `python-unreachable-statements` | 17.8 | 10% | 17.7 | 25% |
| `worktree-gc-report` | 4.8 | 3% | 5.6 | 8% |
| `path-normalization` | 4.7 | 3% | 4.8 | 7% |
| `security-scan` | 3.2 | 2% | 6.5 | 9% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 0.9 | 1% |
| `bot-cascade-advisory` | 0.7 | 0% | 0.7 | 1% |
| 13 stages under 0.5 s in both arms | 2.7 | 1% | 2.7 | 4% |
| Sum of the stage medians | 183.4 | 100% | 69.7 | 100% |
| The hook, wall clock p50 | 170.2 | | 55.7 | |

| Stage, `markdown`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 129.2 | 80% | 28.9 | 42% |
| `python-unreachable-statements` | 17.8 | 11% | 17.8 | 26% |
| `worktree-gc-report` | 4.8 | 3% | 5.6 | 8% |
| `path-normalization` | 4.7 | 3% | 4.8 | 7% |
| `push-ref-staleness` | 1.2 | 1% | 0.7 | 1% |
| `dash-prohibition` | 0.8 | 0% | 1.0 | 1% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `bot-cascade-advisory` | 0.7 | 0% | 1.1 | 2% |
| `security-scan` | 0.5 | 0% | 6.6 | 10% |
| 10 stages under 0.5 s in both arms | 1.7 | 1% | 1.8 | 3% |
| Sum of the stage medians | 162.1 | 100% | 69.1 | 100% |
| The hook, wall clock p50 | 148.9 | | 54.6 | |

| Stage, `workflows`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 173.3 | 83% | 57.2 | 59% |
| `python-unreachable-statements` | 17.7 | 8% | 17.8 | 18% |
| `path-normalization` | 4.7 | 2% | 4.7 | 5% |
| `worktree-gc-report` | 4.7 | 2% | 6.0 | 6% |
| `security-scan` | 3.6 | 2% | 6.8 | 7% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 0.8 | 1% |
| `bot-cascade-advisory` | 0.7 | 0% | 0.6 | 1% |
| 12 stages under 0.5 s in both arms | 2.5 | 1% | 2.5 | 3% |
| Sum of the stage medians | 208.6 | 100% | 97.3 | 100% |
| The hook, wall clock p50 | 196.3 | | 83.2 | |

The cold `python` sample has the same shape as the warm one:
`pre-pr-validation` took 144.9 s in arm A and 29.6 s in arm B at p50 over its 3 pairs of 2026-12-15.
Its reports are `gate-latency-w8/pre-push-python-cold-base.json` and
`gate-latency-w8/pre-push-python-cold-head.json`.

## Gates inside `pre-pr-validation`

`gate-latency-w8/pre-pr-gate-medians-python-warm.json` has the median run time
of each of the 137 gates over the 20 kept runs of each arm of the warm `python` sample (2026-12-15). The
12 slowest gates of arm A:

| Gate inside `pre-pr-validation` | A median (s) | B median (s) |
|---|---|---|
| Citation Freshness (reverse pass) | 21.1 | 22.8 |
| Plugin-Root Interpreter | 16.1 | 16.4 |
| Skill Contract Tests | 9.1 | 9.3 |
| Markdown Link Resolution | 6.5 | 6.7 |
| Subprocess Encoding Convention | 4.4 | 5.5 |
| Duplicate Test Helper Detection | 4.3 | 5.3 |
| Vendor Portability | 4.2 | 4.2 |
| Documented Interpreter Portability | 4.1 | 4.2 |
| Doc Accuracy Same-PR (advisory) | 4.0 | 9.8 |
| Closure Manifest (advisory) | 3.8 | 3.9 |
| Skill Script Portability | 3.6 | 3.7 |
| Index Line Endings | 3.2 | 3.8 |

How to read the table:

- **The gates do not get faster.** The medians of all gates add up to 146.6 s
  in arm A and to 169.3 s in arm B, for the 137 gates at `6f3fa5007e` on 2026-12-15. In arm B the gates run at the same time in
  8 worker processes, so each gate has less of a CPU to itself, and the stage
  still ends in 30.1 s.
- **The floor of the stage.** A stage with workers cannot end before its
  slowest gate. That gate is Citation Freshness (reverse pass) with 22.8 s.
- **Gates that read the diff.** Doc Accuracy Same-PR went from 4.0 s to 9.8 s,
  and `validate_mypy_changed_files` from 0.16 s to 3.54 s. Each reads the
  files that the branch changed, and arm B holds the whole W8 change.
