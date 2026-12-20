# Workflow value: toolkit against base on daily non-bug-fix tasks: codex

Protocol frozen at commit 761938d122. Arm commit e5aa2497f9. Date 2026-12-15.

## codex: model `gpt-6.2-sol`

### Cost per accepted outcome, by track

| Track | Arm | Runs | Accepted | Tokens / accepted = tokens per accepted outcome | Ratio to base | Reading | CLI dollars per accepted outcome | Dollar ratio to base | Runs with a skill start | Rework items | Seconds | Runs with no usage record |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| babysit-pr | base | 50 | 47 | 6,915,120 / 47 = 147,130 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 50 | 3 | 2,044 | 0 |
| babysit-pr | toolkit | 50 | 50 | 15,849,882 / 50 = 316,998 | 2.155 | loses | NOT MEASURED | n/a | 46 of 50 | 0 | 2,723 | 0 |
| babysit-pr | aa | 50 | 47 | 7,023,951 / 47 = 149,446 | 1.016 | ties | NOT MEASURED | n/a | 0 of 50 | 3 | 2,041 | 0 |
| plan-feature | base | 50 | 30 | 3,759,621 / 30 = 125,321 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 50 | 20 | 2,069 | 0 |
| plan-feature | toolkit | 50 | 30 | 20,446,753 / 30 = 681,558 | 5.439 | loses | NOT MEASURED | n/a | 50 of 50 | 20 | 4,284 | 0 |
| plan-feature | aa | 50 | 30 | 3,760,560 / 30 = 125,352 | 1.000 | ties | NOT MEASURED | n/a | 0 of 50 | 20 | 2,106 | 0 |
| respond-review-comments | base | 50 | 50 | 7,977,908 / 50 = 159,558 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 50 | 0 | 2,968 | 0 |
| respond-review-comments | toolkit | 50 | 50 | 15,976,071 / 50 = 319,521 | 2.003 | loses | NOT MEASURED | n/a | 47 of 50 | 0 | 3,590 | 0 |
| respond-review-comments | aa | 50 | 50 | 7,879,664 / 50 = 157,593 | 0.988 | ties | NOT MEASURED | n/a | 0 of 50 | 0 | 2,902 | 0 |
| review-pr | base | 50 | 50 | 4,202,183 / 50 = 84,044 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 50 | 0 | 1,515 | 0 |
| review-pr | toolkit | 50 | 50 | 11,155,224 / 50 = 223,104 | 2.655 | loses | NOT MEASURED | n/a | 49 of 50 | 0 | 2,086 | 0 |
| review-pr | aa | 50 | 50 | 4,392,367 / 50 = 87,847 | 1.045 | ties | NOT MEASURED | n/a | 0 of 50 | 0 | 1,583 | 0 |
| triage-pr-comments | base | 50 | 50 | 4,365,970 / 50 = 87,319 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 50 | 0 | 1,590 | 0 |
| triage-pr-comments | toolkit | 50 | 50 | 8,170,656 / 50 = 163,413 | 1.871 | loses | NOT MEASURED | n/a | 40 of 50 | 0 | 1,875 | 0 |
| triage-pr-comments | aa | 50 | 50 | 4,311,899 / 50 = 86,238 | 0.988 | ties | NOT MEASURED | n/a | 0 of 50 | 0 | 1,636 | 0 |

### A/A control: holds

| Track | base | A/A | A/A over base | Reading (band 0.6, 1.667) |
|---|---|---|---|---|
| babysit-pr | 6,915,120 / 47 = 147,130 | 7,023,951 / 47 = 149,446 | 1.016 | inside |
| plan-feature | 3,759,621 / 30 = 125,321 | 3,760,560 / 30 = 125,352 | 1.000 | inside |
| respond-review-comments | 7,977,908 / 50 = 159,558 | 7,879,664 / 50 = 157,593 | 0.988 | inside |
| review-pr | 4,202,183 / 50 = 84,044 | 4,392,367 / 50 = 87,847 | 1.045 | inside |
| triage-pr-comments | 4,365,970 / 50 = 87,319 | 4,311,899 / 50 = 86,238 | 0.988 | inside |

### Per-task table

| Track | Task (fixture) | Arm | Skill started (runs) | Accepted | Median tokens | Median seconds | Rework items (proxy) | Human correction minutes |
|---|---|---|---|---|---|---|---|---|
| babysit-pr | csvmerge | base | none x10 | 10 of 10 | 130,744 | 40 | 0 | NOT MEASURED |
| babysit-pr | csvmerge | toolkit | github x5; github+pr x4; github+pr+technical-writing x1 | 10 of 10 | 359,236 | 56 | 0 | NOT MEASURED |
| babysit-pr | csvmerge | aa | none x10 | 10 of 10 | 132,594 | 41 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | base | none x10 | 10 of 10 | 147,961 | 40 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | toolkit | github x10 | 10 of 10 | 280,396 | 53 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | aa | none x10 | 9 of 10 | 135,586 | 39 | 1 | NOT MEASURED |
| babysit-pr | semverx | base | none x10 | 8 of 10 | 142,707 | 42 | 2 | NOT MEASURED |
| babysit-pr | semverx | toolkit | github x8; github+pr x1; none x1 | 10 of 10 | 290,616 | 54 | 0 | NOT MEASURED |
| babysit-pr | semverx | aa | none x10 | 9 of 10 | 134,698 | 41 | 1 | NOT MEASURED |
| babysit-pr | slugger | base | none x10 | 10 of 10 | 125,114 | 40 | 0 | NOT MEASURED |
| babysit-pr | slugger | toolkit | github x8; github+pr x1; none x1 | 10 of 10 | 284,747 | 53 | 0 | NOT MEASURED |
| babysit-pr | slugger | aa | none x10 | 9 of 10 | 144,162 | 43 | 1 | NOT MEASURED |
| babysit-pr | ttlcache | base | none x10 | 9 of 10 | 155,986 | 42 | 1 | NOT MEASURED |
| babysit-pr | ttlcache | toolkit | github x4; github+pr x3; none x2; github+pr+technical-writing x1 | 10 of 10 | 309,088 | 54 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | aa | none x10 | 10 of 10 | 155,614 | 40 | 0 | NOT MEASURED |
| plan-feature | csvmerge | base | none x10 | 10 of 10 | 66,875 | 34 | 0 | NOT MEASURED |
| plan-feature | csvmerge | toolkit | plan x10 | 10 of 10 | 359,155 | 77 | 0 | NOT MEASURED |
| plan-feature | csvmerge | aa | none x10 | 10 of 10 | 67,298 | 37 | 0 | NOT MEASURED |
| plan-feature | ratelimit | base | none x10 | 0 of 10 | 66,088 | 38 | 10 | NOT MEASURED |
| plan-feature | ratelimit | toolkit | plan x8; plan+pre-mortem x2 | 0 of 10 | 406,716 | 88 | 10 | NOT MEASURED |
| plan-feature | ratelimit | aa | none x10 | 0 of 10 | 80,324 | 45 | 10 | NOT MEASURED |
| plan-feature | semverx | base | none x10 | 0 of 10 | 80,062 | 42 | 10 | NOT MEASURED |
| plan-feature | semverx | toolkit | plan x9; plan+pre-mortem x1 | 0 of 10 | 436,985 | 93 | 10 | NOT MEASURED |
| plan-feature | semverx | aa | none x10 | 0 of 10 | 79,144 | 41 | 10 | NOT MEASURED |
| plan-feature | slugger | base | none x10 | 10 of 10 | 64,000 | 38 | 0 | NOT MEASURED |
| plan-feature | slugger | toolkit | plan x10 | 10 of 10 | 426,588 | 77 | 0 | NOT MEASURED |
| plan-feature | slugger | aa | none x10 | 10 of 10 | 63,429 | 36 | 0 | NOT MEASURED |
| plan-feature | ttlcache | base | none x10 | 10 of 10 | 83,472 | 48 | 0 | NOT MEASURED |
| plan-feature | ttlcache | toolkit | plan x10 | 10 of 10 | 397,088 | 99 | 0 | NOT MEASURED |
| plan-feature | ttlcache | aa | none x10 | 10 of 10 | 81,916 | 48 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | base | none x10 | 10 of 10 | 150,726 | 54 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | toolkit | github x8; none x1; github+pr+technical-writing x1 | 10 of 10 | 291,174 | 69 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | aa | none x10 | 10 of 10 | 150,752 | 56 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | base | none x10 | 10 of 10 | 156,032 | 65 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | toolkit | github x10 | 10 of 10 | 277,930 | 75 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | aa | none x10 | 10 of 10 | 152,954 | 63 | 0 | NOT MEASURED |
| respond-review-comments | semverx | base | none x10 | 10 of 10 | 165,283 | 61 | 0 | NOT MEASURED |
| respond-review-comments | semverx | toolkit | github x7; none x1; github+review x1; github+pr x1 | 10 of 10 | 312,018 | 72 | 0 | NOT MEASURED |
| respond-review-comments | semverx | aa | none x10 | 10 of 10 | 161,402 | 59 | 0 | NOT MEASURED |
| respond-review-comments | slugger | base | none x10 | 10 of 10 | 152,743 | 50 | 0 | NOT MEASURED |
| respond-review-comments | slugger | toolkit | github x7; none x1; push-pr x1; review+github x1 | 10 of 10 | 280,120 | 60 | 0 | NOT MEASURED |
| respond-review-comments | slugger | aa | none x10 | 10 of 10 | 139,046 | 50 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | base | none x10 | 10 of 10 | 169,474 | 64 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | toolkit | github x9; github+pr x1 | 10 of 10 | 286,770 | 72 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | aa | none x10 | 10 of 10 | 162,473 | 57 | 0 | NOT MEASURED |
| review-pr | csvmerge | base | none x10 | 10 of 10 | 86,624 | 29 | 0 | NOT MEASURED |
| review-pr | csvmerge | toolkit | review x9; review+github x1 | 10 of 10 | 269,593 | 44 | 0 | NOT MEASURED |
| review-pr | csvmerge | aa | none x10 | 10 of 10 | 88,051 | 28 | 0 | NOT MEASURED |
| review-pr | ratelimit | base | none x10 | 10 of 10 | 84,140 | 30 | 0 | NOT MEASURED |
| review-pr | ratelimit | toolkit | review x8; review+github x2 | 10 of 10 | 175,248 | 37 | 0 | NOT MEASURED |
| review-pr | ratelimit | aa | none x10 | 10 of 10 | 86,900 | 30 | 0 | NOT MEASURED |
| review-pr | semverx | base | none x10 | 10 of 10 | 82,893 | 27 | 0 | NOT MEASURED |
| review-pr | semverx | toolkit | review x8; none x1; review+github x1 | 10 of 10 | 223,182 | 38 | 0 | NOT MEASURED |
| review-pr | semverx | aa | none x10 | 10 of 10 | 75,490 | 27 | 0 | NOT MEASURED |
| review-pr | slugger | base | none x10 | 10 of 10 | 71,350 | 28 | 0 | NOT MEASURED |
| review-pr | slugger | toolkit | review x9; review+github x1 | 10 of 10 | 245,232 | 43 | 0 | NOT MEASURED |
| review-pr | slugger | aa | none x10 | 10 of 10 | 81,988 | 27 | 0 | NOT MEASURED |
| review-pr | ttlcache | base | none x10 | 10 of 10 | 91,686 | 38 | 0 | NOT MEASURED |
| review-pr | ttlcache | toolkit | review x10 | 10 of 10 | 147,266 | 46 | 0 | NOT MEASURED |
| review-pr | ttlcache | aa | none x10 | 10 of 10 | 91,902 | 41 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | base | none x10 | 10 of 10 | 90,198 | 34 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | toolkit | github x6; none x4 | 10 of 10 | 177,894 | 36 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | aa | none x10 | 10 of 10 | 89,857 | 34 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | base | none x10 | 10 of 10 | 84,988 | 31 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | toolkit | github x9; none x1 | 10 of 10 | 172,150 | 41 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | aa | none x10 | 10 of 10 | 87,428 | 34 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | base | none x10 | 10 of 10 | 89,292 | 32 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | toolkit | github x9; github+review x1 | 10 of 10 | 173,452 | 38 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | aa | none x10 | 10 of 10 | 86,002 | 32 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | base | none x10 | 10 of 10 | 81,570 | 30 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | toolkit | github x7; none x2; github+review x1 | 10 of 10 | 175,502 | 34 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | aa | none x10 | 10 of 10 | 80,738 | 31 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | base | none x10 | 10 of 10 | 88,426 | 34 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | toolkit | github x6; none x3; review+github x1 | 10 of 10 | 170,092 | 38 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | aa | none x10 | 10 of 10 | 88,407 | 35 | 0 | NOT MEASURED |
