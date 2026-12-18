---
type: metrics
id: gate-latency-w8-stages
title: Stage and gate times of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: draft
---

# Stage and gate times of the paired pre-push runs for workstream W8

The seventh set ran on 2026-12-18 UTC. Arm A used `b3b27f5940` and
arm B used `bd57d1fac5` (2026-12-17). See `gate-latency-w8-results.md`
for load and limits.

## Stages of the hook

Each stage is a lefthook job. Shares use the sum of nearest-rank job
p50 values within each arm. Jobs overlap, so the sum can exceed the
hook p50. Both arms ran the same jobs for each class. On 2026-12-18 UTC
the pre-PR job p50 fell from 142.1 s to 29.1 s over the 20 warm Python
pairs. The tables group jobs whose p50 was below 0.5 s in both arms.

| Stage, `python`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 142.1 | 81% | 29.1 | 43% |
| `python-unreachable-statements` | 17.3 | 10% | 17.4 | 25% |
| `path-normalization` | 4.7 | 3% | 4.8 | 7% |
| `worktree-gc-report` | 4.2 | 2% | 4.8 | 7% |
| `security-scan` | 3.2 | 2% | 7.4 | 11% |
| `python-unused-arguments` | 0.8 | 0% | 0.7 | 1% |
| `dash-prohibition` | 0.7 | 0% | 0.9 | 1% |
| `bot-cascade-advisory` | 0.6 | 0% | 0.6 | 1% |
| 13 stages under 0.5 s in both arms | 2.6 | 1% | 2.6 | 4% |
| Sum of stage p50 values | 176.2 | 100% | 68.3 | 100% |
| The hook, wall clock p50 | 163.9 | | 55.1 | |

| Stage, `markdown`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 129.0 | 80% | 28.2 | 42% |
| `python-unreachable-statements` | 17.5 | 11% | 17.6 | 26% |
| `path-normalization` | 4.8 | 3% | 4.8 | 7% |
| `worktree-gc-report` | 4.3 | 3% | 5.0 | 7% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 0.9 | 1% |
| `bot-cascade-advisory` | 0.6 | 0% | 0.6 | 1% |
| `security-scan` | 0.5 | 0% | 7.4 | 11% |
| 11 stages under 0.5 s in both arms | 2.1 | 1% | 2.2 | 3% |
| Sum of stage p50 values | 160.3 | 100% | 67.5 | 100% |
| The hook, wall clock p50 | 148.7 | | 54.6 | |

| Stage, `workflows`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 177.0 | 83% | 58.3 | 58% |
| `python-unreachable-statements` | 17.9 | 8% | 18.2 | 18% |
| `path-normalization` | 5.0 | 2% | 5.0 | 5% |
| `worktree-gc-report` | 5.0 | 2% | 6.5 | 6% |
| `security-scan` | 3.7 | 2% | 8.1 | 8% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 1.0 | 1% |
| `bot-cascade-advisory` | 0.7 | 0% | 0.6 | 1% |
| 12 stages under 0.5 s in both arms | 2.6 | 1% | 2.6 | 3% |
| Sum of stage p50 values | 213.3 | 100% | 101.1 | 100% |
| The hook, wall clock p50 | 200.4 | | 86.6 | |

## Gates inside pre-pr-validation

The files `pre-pr-gate-medians-python-warm.json`,
`pre-pr-gate-medians-markdown-warm.json` and
`pre-pr-gate-medians-workflows-warm.json` in `gate-latency-w8/` record
each of the 137 gates on 2026-12-18 UTC. The table gives the 12 largest
serial medians for warm Python.

| Gate inside `pre-pr-validation` | A median (s) | B median (s) |
|---|---|---|
| Citation Freshness (reverse pass) | 20.5 | 22.2 |
| Plugin-Root Interpreter | 15.9 | 16.1 |
| Skill Contract Tests | 9.0 | 9.1 |
| Markdown Link Resolution | 6.4 | 6.4 |
| Subprocess Encoding Convention | 4.3 | 5.1 |
| Duplicate Test Helper Detection | 4.2 | 5.0 |
| Vendor Portability | 4.0 | 4.1 |
| Doc Accuracy Same-PR (advisory) | 3.8 | 11.2 |
| Closure Manifest (advisory) | 3.7 | 3.8 |
| Skill Script Portability | 3.5 | 3.6 |
| Documented Interpreter Portability | 3.4 | 3.5 |
| Index Line Endings | 3.3 | 3.8 |

On 2026-12-18 UTC the 137 gate medians over 20 warm Python pairs
summed to 141.8 s in arm A and 165.5 s in arm B. Gates overlap in arm B.
Some gates took longer. The median for `Doc Accuracy Same-PR (advisory)`
rose from 3.84 s to 11.25 s and `validate_mypy_changed_files` rose
from 0.15 s to 3.77 s. These measurements describe one host.
