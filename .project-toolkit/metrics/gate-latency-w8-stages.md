---
type: metrics
id: gate-latency-w8-stages
title: Stage and gate times of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: draft
---

# Stage and gate times of the paired pre-push runs for workstream W8

The fifth set ran on 2026-12-17 UTC. Arm A used `680237fcaa` and
arm B used `0d207d0736` (2026-12-17). See `gate-latency-w8-results.md`
for load and limits.

## Stages of the hook

Each stage is a lefthook job. Shares use the sum of nearest-rank job
p50 values within each arm. Jobs overlap, so the sum can exceed the
hook p50. Both arms ran the same jobs for each class. On 2026-12-17
the pre-PR job p50 fell from 143.5 s to 29.5 s over the 20 warm Python
pairs. The tables group jobs whose p50 was below 0.5 s in both arms.

| Stage, `python`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 143.5 | 81% | 29.5 | 43% |
| `python-unreachable-statements` | 17.4 | 10% | 17.4 | 25% |
| `path-normalization` | 4.8 | 3% | 4.8 | 7% |
| `worktree-gc-report` | 4.3 | 2% | 5.0 | 7% |
| `security-scan` | 3.2 | 2% | 7.2 | 10% |
| `python-unused-arguments` | 0.7 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 0.9 | 1% |
| `bot-cascade-advisory` | 0.6 | 0% | 0.7 | 1% |
| 13 stages under 0.5 s in both arms | 2.6 | 1% | 2.6 | 4% |
| Sum of stage p50 values | 177.9 | 100% | 68.7 | 100% |
| The hook, wall clock p50 | 165.4 | | 55.4 | |

| Stage, `markdown`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 126.8 | 80% | 27.8 | 42% |
| `python-unreachable-statements` | 17.4 | 11% | 17.4 | 26% |
| `path-normalization` | 4.8 | 3% | 4.8 | 7% |
| `worktree-gc-report` | 4.4 | 3% | 4.9 | 7% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 0.9 | 1% |
| `bot-cascade-advisory` | 0.6 | 0% | 0.7 | 1% |
| `security-scan` | 0.5 | 0% | 7.0 | 11% |
| 11 stages under 0.5 s in both arms | 2.1 | 1% | 2.1 | 3% |
| Sum of stage p50 values | 158.1 | 100% | 66.2 | 100% |
| The hook, wall clock p50 | 145.8 | | 53.3 | |

| Stage, `workflows`, warm | A p50 (s) | A share | B p50 (s) | B share |
|---|---|---|---|---|
| `pre-pr-validation` | 173.3 | 83% | 55.6 | 58% |
| `python-unreachable-statements` | 17.5 | 8% | 17.5 | 18% |
| `path-normalization` | 4.8 | 2% | 4.8 | 5% |
| `worktree-gc-report` | 4.5 | 2% | 4.9 | 5% |
| `security-scan` | 3.6 | 2% | 7.5 | 8% |
| `python-unused-arguments` | 0.8 | 0% | 0.8 | 1% |
| `dash-prohibition` | 0.7 | 0% | 0.9 | 1% |
| `bot-cascade-advisory` | 0.6 | 0% | 0.7 | 1% |
| 12 stages under 0.5 s in both arms | 2.5 | 1% | 2.6 | 3% |
| Sum of stage p50 values | 208.3 | 100% | 95.2 | 100% |
| The hook, wall clock p50 | 195.7 | | 81.8 | |

## Gates inside pre-pr-validation

The files `pre-pr-gate-medians-python-warm.json`,
`pre-pr-gate-medians-markdown-warm.json` and
`pre-pr-gate-medians-workflows-warm.json` in `gate-latency-w8/` record
each of the 137 gates on 2026-12-17. The table gives the 12 largest
serial medians for warm Python.

| Gate inside `pre-pr-validation` | A median (s) | B median (s) |
|---|---|---|
| Citation Freshness (reverse pass) | 20.7 | 22.4 |
| Plugin-Root Interpreter | 15.9 | 16.2 |
| Skill Contract Tests | 9.0 | 9.1 |
| Markdown Link Resolution | 6.4 | 6.6 |
| Subprocess Encoding Convention | 4.3 | 5.2 |
| Duplicate Test Helper Detection | 4.2 | 5.1 |
| Vendor Portability | 4.1 | 4.1 |
| Doc Accuracy Same-PR (advisory) | 3.9 | 11.3 |
| Closure Manifest (advisory) | 3.7 | 3.8 |
| Skill Script Portability | 3.5 | 3.6 |
| Documented Interpreter Portability | 3.4 | 3.4 |
| Index Line Endings | 3.3 | 3.9 |

On 2026-12-17 the 137 gate medians over 20 warm Python pairs summed
to 142.8 s in arm A and 167.0 s in arm B. Gates overlap in arm B.
Some gates took longer. The median for `Doc Accuracy Same-PR (advisory)`
rose from 3.86 s to 11.29 s and `validate_mypy_changed_files` rose
from 0.15 s to 3.69 s. These measurements describe one host.
