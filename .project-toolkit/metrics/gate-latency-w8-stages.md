---
type: metrics
id: gate-latency-w8-stages
title: Stage and gate times of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: draft
---

# Stage and gate times of the paired pre-push runs for workstream W8

The eighth set ran on 2026-12-23 UTC. Arm A used `16a0f69152` and
arm B used `676452d9b4` (2026-12-23). See `gate-latency-w8-results.md`
for load and limits.

## Stages of the hook

Each stage is a lefthook job. Shares use the sum of nearest-rank job
p50 values within each arm. Jobs overlap, so the sum can exceed the
hook p50. Both arms ran the same jobs for each class. On 2026-12-23 UTC
the pre-PR job p50 fell from 154.9 s to 31.5 s over the 20 warm Python
pairs. The tables group jobs whose p50 was below 0.5 s in both arms.

| Stage, `python`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 154.9 | 80% | 31.5 | 40% |
| `python-unreachable-statements` | 18.4 | 10% | 18.4 | 23% |
| `worktree-gc-report` | 6.4 | 3% | 7.2 | 9% |
| `path-normalization` | 5.1 | 3% | 5.1 | 6% |
| `security-scan` | 3.3 | 2% | 10.8 | 14% |
| `python-unused-arguments` | 0.8 | 0% | 0.9 | 1% |
| `dash-prohibition` | 0.7 | 0% | 1.2 | 2% |
| `bot-cascade-advisory` | 0.7 | 0% | 0.7 | 1% |
| 13 stages under 0.5 s in both arms | 2.8 | 1% | 2.9 | 4% |
| Sum of stage p50 values | 193.1 | 100% | 78.8 | 100% |
| The hook, wall clock p50 | 178.0 | | 62.1 | |

| Stage, `markdown`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 138.7 | 80% | 31.6 | 40% |
| `python-unreachable-statements` | 18.4 | 11% | 18.7 | 24% |
| `worktree-gc-report` | 6.7 | 4% | 7.3 | 9% |
| `path-normalization` | 5.1 | 3% | 5.1 | 6% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 1.3 | 2% |
| `bot-cascade-advisory` | 0.7 | 0% | 0.7 | 1% |
| `security-scan` | 0.6 | 0% | 10.9 | 14% |
| 11 stages under 0.5 s in both arms | 2.3 | 1% | 2.5 | 3% |
| Sum of stage p50 values | 173.9 | 100% | 78.9 | 100% |
| The hook, wall clock p50 | 158.9 | | 62.6 | |

| Stage, `workflows`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 182.1 | 82% | 57.6 | 55% |
| `python-unreachable-statements` | 18.6 | 8% | 18.5 | 18% |
| `worktree-gc-report` | 6.5 | 3% | 7.3 | 7% |
| `path-normalization` | 5.1 | 2% | 5.2 | 5% |
| `security-scan` | 3.7 | 2% | 11.1 | 11% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 1.2 | 1% |
| `bot-cascade-advisory` | 0.7 | 0% | 0.7 | 1% |
| 12 stages under 0.5 s in both arms | 2.7 | 1% | 2.7 | 3% |
| Sum of stage p50 values | 220.9 | 100% | 105.3 | 100% |
| The hook, wall clock p50 | 205.6 | | 88.6 | |

## Gates inside pre-pr-validation

The files `pre-pr-gate-medians-python-warm.json`,
`pre-pr-gate-medians-markdown-warm.json` and
`pre-pr-gate-medians-workflows-warm.json` in `gate-latency-w8/` record
each of the 138 gates on 2026-12-23 UTC. The table gives the 12 largest
serial medians for warm Python.

| Gate inside `pre-pr-validation` | A median (s) | B median (s) |
|---|---|---|
| Citation Freshness (reverse pass) | 21.7 | 23.4 |
| Plugin-Root Interpreter | 15.6 | 15.8 |
| Skill Contract Tests | 9.3 | 9.5 |
| Markdown Link Resolution | 8.6 | 8.4 |
| Duplicate Test Helper Detection | 4.6 | 5.7 |
| Subprocess Encoding Convention | 4.4 | 5.6 |
| Doc Accuracy Same-PR (advisory) | 4.2 | 14.9 |
| Documented Interpreter Portability | 4.2 | 4.3 |
| Vendor Portability | 4.2 | 4.2 |
| validate_serena_memory_worktree_scope | 4.1 | 4.5 |
| Index Line Endings | 3.7 | 4.5 |
| Closure Manifest (advisory) | 3.7 | 3.8 |

On 2026-12-23 UTC the 138 gate medians over 20 warm Python pairs
summed to 154.6 s in arm A and 186.9 s in arm B. Gates overlap in arm B.
Some gates took longer. The median for `Doc Accuracy Same-PR (advisory)`
rose from 4.25 s to 14.93 s and `validate_mypy_changed_files` rose
from 0.17 s to 4.92 s. These measurements describe one host.
