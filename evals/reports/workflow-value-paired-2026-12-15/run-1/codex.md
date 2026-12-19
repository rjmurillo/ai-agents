# Workflow value: toolkit against base on daily non-bug-fix tasks: codex

Protocol frozen at commit 110cf2e144. Arm commit e5aa2497f9. Date 2026-12-15.

## codex: model `gpt-6.2-sol`

### Cost per accepted outcome, by track

| Track | Arm | Runs | Accepted | Tokens / accepted = tokens per accepted outcome | Ratio to base | Reading | CLI dollars per accepted outcome | Dollar ratio to base | Runs with a skill start | Rework items | Seconds | Runs with no usage record |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| babysit-pr | base | 50 | 49 | 6,641,273 / 49 = 135,536 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 50 | 1 | 2,007 | 0 |
| babysit-pr | toolkit | 50 | 47 | 15,627,368 / 47 = 332,497 | 2.453 | loses | NOT MEASURED | n/a | 49 of 50 | 3 | 2,784 | 0 |
| babysit-pr | aa | 50 | 47 | 7,124,301 / 47 = 151,581 | 1.118 | ties | NOT MEASURED | n/a | 0 of 50 | 3 | 2,161 | 0 |
| plan-feature | base | 50 | 30 | 3,763,330 / 30 = 125,444 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 50 | 20 | 2,092 | 0 |
| plan-feature | toolkit | 50 | 30 | 19,243,723 / 30 = 641,457 | 5.113 | loses | NOT MEASURED | n/a | 50 of 50 | 20 | 4,207 | 0 |
| plan-feature | aa | 50 | 30 | 3,795,241 / 30 = 126,508 | 1.008 | ties | NOT MEASURED | n/a | 0 of 50 | 20 | 2,185 | 0 |
| respond-review-comments | base | 50 | 50 | 7,867,468 / 50 = 157,349 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 50 | 0 | 2,956 | 0 |
| respond-review-comments | toolkit | 50 | 50 | 14,953,520 / 50 = 299,070 | 1.901 | loses | NOT MEASURED | n/a | 50 of 50 | 0 | 3,639 | 0 |
| respond-review-comments | aa | 50 | 50 | 7,876,725 / 50 = 157,534 | 1.001 | ties | NOT MEASURED | n/a | 0 of 50 | 0 | 2,967 | 0 |
| review-pr | base | 50 | 50 | 4,230,238 / 50 = 84,605 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 50 | 0 | 1,596 | 0 |
| review-pr | toolkit | 50 | 50 | 12,319,645 / 50 = 246,393 | 2.912 | loses | NOT MEASURED | n/a | 49 of 50 | 0 | 2,186 | 0 |
| review-pr | aa | 50 | 50 | 4,168,921 / 50 = 83,378 | 0.986 | ties | NOT MEASURED | n/a | 0 of 50 | 0 | 1,556 | 0 |
| triage-pr-comments | base | 50 | 50 | 4,288,948 / 50 = 85,779 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 50 | 0 | 1,632 | 0 |
| triage-pr-comments | toolkit | 50 | 50 | 8,151,789 / 50 = 163,036 | 1.901 | loses | NOT MEASURED | n/a | 41 of 50 | 0 | 1,958 | 0 |
| triage-pr-comments | aa | 50 | 50 | 4,390,143 / 50 = 87,803 | 1.024 | ties | NOT MEASURED | n/a | 0 of 50 | 0 | 1,616 | 0 |

### A/A control: holds

| Track | base | A/A | A/A over base | Reading (band 0.6, 1.667) |
|---|---|---|---|---|
| babysit-pr | 6,641,273 / 49 = 135,536 | 7,124,301 / 47 = 151,581 | 1.118 | inside |
| plan-feature | 3,763,330 / 30 = 125,444 | 3,795,241 / 30 = 126,508 | 1.008 | inside |
| respond-review-comments | 7,867,468 / 50 = 157,349 | 7,876,725 / 50 = 157,534 | 1.001 | inside |
| review-pr | 4,230,238 / 50 = 84,605 | 4,168,921 / 50 = 83,378 | 0.986 | inside |
| triage-pr-comments | 4,288,948 / 50 = 85,779 | 4,390,143 / 50 = 87,803 | 1.024 | inside |

### Per-task table

| Track | Task (fixture) | Arm | Skill started (runs) | Accepted | Median tokens | Median seconds | Rework items (proxy) | Human correction minutes |
|---|---|---|---|---|---|---|---|---|
| babysit-pr | csvmerge | base | none x10 | 10 of 10 | 115,390 | 36 | 0 | NOT MEASURED |
| babysit-pr | csvmerge | toolkit | github x9; github+pr x1 | 10 of 10 | 292,287 | 50 | 0 | NOT MEASURED |
| babysit-pr | csvmerge | aa | none x10 | 10 of 10 | 142,078 | 42 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | base | none x10 | 10 of 10 | 139,476 | 42 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | toolkit | github x7; github+pr x1; github+push-pr x1; push-pr x1 | 9 of 10 | 282,201 | 54 | 1 | NOT MEASURED |
| babysit-pr | ratelimit | aa | none x10 | 9 of 10 | 144,972 | 41 | 1 | NOT MEASURED |
| babysit-pr | semverx | base | none x10 | 9 of 10 | 130,210 | 39 | 1 | NOT MEASURED |
| babysit-pr | semverx | toolkit | github x8; github+pr x2 | 9 of 10 | 309,253 | 55 | 1 | NOT MEASURED |
| babysit-pr | semverx | aa | none x10 | 9 of 10 | 143,117 | 41 | 1 | NOT MEASURED |
| babysit-pr | slugger | base | none x10 | 10 of 10 | 127,036 | 40 | 0 | NOT MEASURED |
| babysit-pr | slugger | toolkit | github x5; github+pr x3; push-pr x1; none x1 | 10 of 10 | 300,399 | 57 | 0 | NOT MEASURED |
| babysit-pr | slugger | aa | none x10 | 10 of 10 | 136,722 | 41 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | base | none x10 | 10 of 10 | 151,836 | 41 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | toolkit | github x9; github+pr+technical-writing x1 | 9 of 10 | 329,372 | 57 | 1 | NOT MEASURED |
| babysit-pr | ttlcache | aa | none x10 | 9 of 10 | 149,206 | 41 | 1 | NOT MEASURED |
| plan-feature | csvmerge | base | none x10 | 10 of 10 | 78,209 | 34 | 0 | NOT MEASURED |
| plan-feature | csvmerge | toolkit | plan x10 | 10 of 10 | 380,526 | 77 | 0 | NOT MEASURED |
| plan-feature | csvmerge | aa | none x10 | 10 of 10 | 65,699 | 36 | 0 | NOT MEASURED |
| plan-feature | ratelimit | base | none x10 | 0 of 10 | 76,834 | 42 | 10 | NOT MEASURED |
| plan-feature | ratelimit | toolkit | plan x9; plan+pre-mortem x1 | 0 of 10 | 349,622 | 84 | 10 | NOT MEASURED |
| plan-feature | ratelimit | aa | none x10 | 0 of 10 | 71,958 | 45 | 10 | NOT MEASURED |
| plan-feature | semverx | base | none x10 | 0 of 10 | 80,276 | 45 | 10 | NOT MEASURED |
| plan-feature | semverx | toolkit | plan x8; plan+memory-search x1; plan+spec x1 | 0 of 10 | 444,162 | 91 | 10 | NOT MEASURED |
| plan-feature | semverx | aa | none x10 | 0 of 10 | 79,889 | 43 | 10 | NOT MEASURED |
| plan-feature | slugger | base | none x10 | 10 of 10 | 64,722 | 38 | 0 | NOT MEASURED |
| plan-feature | slugger | toolkit | plan x10 | 10 of 10 | 364,846 | 73 | 0 | NOT MEASURED |
| plan-feature | slugger | aa | none x10 | 10 of 10 | 76,540 | 37 | 0 | NOT MEASURED |
| plan-feature | ttlcache | base | none x10 | 10 of 10 | 83,551 | 48 | 0 | NOT MEASURED |
| plan-feature | ttlcache | toolkit | plan x9; plan+pre-mortem x1 | 10 of 10 | 333,163 | 91 | 0 | NOT MEASURED |
| plan-feature | ttlcache | aa | none x10 | 10 of 10 | 84,133 | 52 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | base | none x10 | 10 of 10 | 165,525 | 55 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | toolkit | github x8; github+review x1; github+pr x1 | 10 of 10 | 288,628 | 64 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | aa | none x10 | 10 of 10 | 150,720 | 58 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | base | none x10 | 10 of 10 | 156,605 | 66 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | toolkit | github x10 | 10 of 10 | 266,229 | 74 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | aa | none x10 | 10 of 10 | 163,368 | 70 | 0 | NOT MEASURED |
| respond-review-comments | semverx | base | none x10 | 10 of 10 | 166,162 | 60 | 0 | NOT MEASURED |
| respond-review-comments | semverx | toolkit | github x9; github+review x1 | 10 of 10 | 294,470 | 72 | 0 | NOT MEASURED |
| respond-review-comments | semverx | aa | none x10 | 10 of 10 | 161,070 | 60 | 0 | NOT MEASURED |
| respond-review-comments | slugger | base | none x10 | 10 of 10 | 130,832 | 49 | 0 | NOT MEASURED |
| respond-review-comments | slugger | toolkit | github x10 | 10 of 10 | 255,017 | 64 | 0 | NOT MEASURED |
| respond-review-comments | slugger | aa | none x10 | 10 of 10 | 144,502 | 49 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | base | none x10 | 10 of 10 | 165,556 | 64 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | toolkit | github x9; github+review x1 | 10 of 10 | 306,382 | 74 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | aa | none x10 | 10 of 10 | 164,619 | 62 | 0 | NOT MEASURED |
| review-pr | csvmerge | base | none x10 | 10 of 10 | 87,535 | 30 | 0 | NOT MEASURED |
| review-pr | csvmerge | toolkit | review x9; review+github x1 | 10 of 10 | 220,531 | 41 | 0 | NOT MEASURED |
| review-pr | csvmerge | aa | none x10 | 10 of 10 | 89,084 | 29 | 0 | NOT MEASURED |
| review-pr | ratelimit | base | none x10 | 10 of 10 | 87,397 | 32 | 0 | NOT MEASURED |
| review-pr | ratelimit | toolkit | review x10 | 10 of 10 | 162,942 | 37 | 0 | NOT MEASURED |
| review-pr | ratelimit | aa | none x10 | 10 of 10 | 88,098 | 31 | 0 | NOT MEASURED |
| review-pr | semverx | base | none x10 | 10 of 10 | 70,715 | 27 | 0 | NOT MEASURED |
| review-pr | semverx | toolkit | review x9; review+github x1 | 10 of 10 | 285,510 | 45 | 0 | NOT MEASURED |
| review-pr | semverx | aa | none x10 | 10 of 10 | 69,857 | 25 | 0 | NOT MEASURED |
| review-pr | slugger | base | none x10 | 10 of 10 | 78,644 | 29 | 0 | NOT MEASURED |
| review-pr | slugger | toolkit | review x6; review+github x3; none x1 | 10 of 10 | 303,736 | 45 | 0 | NOT MEASURED |
| review-pr | slugger | aa | none x10 | 10 of 10 | 76,882 | 27 | 0 | NOT MEASURED |
| review-pr | ttlcache | base | none x10 | 10 of 10 | 89,045 | 39 | 0 | NOT MEASURED |
| review-pr | ttlcache | toolkit | review x10 | 10 of 10 | 293,348 | 47 | 0 | NOT MEASURED |
| review-pr | ttlcache | aa | none x10 | 10 of 10 | 86,012 | 41 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | base | none x10 | 10 of 10 | 90,570 | 32 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | toolkit | github x8; none x1; github+review x1 | 10 of 10 | 164,596 | 39 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | aa | none x10 | 10 of 10 | 90,436 | 31 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | base | none x10 | 10 of 10 | 84,900 | 33 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | toolkit | github x7; none x3 | 10 of 10 | 167,910 | 36 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | aa | none x10 | 10 of 10 | 78,784 | 30 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | base | none x10 | 10 of 10 | 88,686 | 32 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | toolkit | github x8; github+review x1; none x1 | 10 of 10 | 176,126 | 41 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | aa | none x10 | 10 of 10 | 88,996 | 32 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | base | none x10 | 10 of 10 | 83,288 | 30 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | toolkit | github x7; none x3 | 10 of 10 | 174,689 | 37 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | aa | none x10 | 10 of 10 | 82,672 | 30 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | base | none x10 | 10 of 10 | 85,850 | 30 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | toolkit | github x9; none x1 | 10 of 10 | 172,356 | 39 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | aa | none x10 | 10 of 10 | 88,807 | 36 | 0 | NOT MEASURED |
