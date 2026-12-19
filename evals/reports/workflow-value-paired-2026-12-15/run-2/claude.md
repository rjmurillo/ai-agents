# Workflow value: toolkit against base on daily non-bug-fix tasks: claude

Protocol frozen at commit 761938d122. Arm commit e5aa2497f9. Date 2026-12-15.

## claude: model `claude-sonnet-5-5`

### Cost per accepted outcome, by track

| Track | Arm | Runs | Accepted | Tokens / accepted = tokens per accepted outcome | Ratio to base | Reading | CLI dollars per accepted outcome | Dollar ratio to base | Runs with a skill start | Rework items | Seconds | Runs with no usage record |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| babysit-pr | base | 50 | 50 | 9,066,212 / 50 = 181,324 | 1.000 | baseline | $3.09 / 50 = $0.062 | 1.000 | 0 of 50 | 0 | 2,024 | 0 |
| babysit-pr | toolkit | 50 | 50 | 12,235,198 / 50 = 244,704 | 1.350 | ties | $4.30 / 50 = $0.086 | 1.391 | 1 of 50 | 0 | 2,102 | 0 |
| babysit-pr | lean | 50 | 49 | 10,037,422 / 49 = 204,845 | 1.130 | ties | $3.53 / 49 = $0.072 | 1.165 | 0 of 50 | 1 | 2,183 | 0 |
| babysit-pr | aa | 50 | 50 | 8,892,214 / 50 = 177,844 | 0.981 | ties | $3.06 / 50 = $0.061 | 0.992 | 0 of 50 | 0 | 2,211 | 0 |
| plan-feature | base | 50 | 37 | 4,821,535 / 37 = 130,312 | 1.000 | baseline | $4.81 / 37 = $0.130 | 1.000 | 0 of 50 | 13 | 2,005 | 0 |
| plan-feature | toolkit | 50 | 39 | 7,036,074 / 39 = 180,412 | 1.384 | ties | $6.17 / 39 = $0.158 | 1.217 | 0 of 50 | 11 | 2,256 | 0 |
| plan-feature | lean | 50 | 38 | 5,526,331 / 38 = 145,430 | 1.116 | ties | $5.30 / 38 = $0.139 | 1.072 | 0 of 50 | 12 | 2,126 | 0 |
| plan-feature | aa | 50 | 40 | 4,898,029 / 40 = 122,451 | 0.940 | ties | $4.82 / 40 = $0.120 | 0.926 | 0 of 50 | 10 | 2,016 | 0 |
| respond-review-comments | base | 50 | 49 | 8,084,956 / 49 = 164,999 | 1.000 | baseline | $3.74 / 49 = $0.076 | 1.000 | 0 of 50 | 1 | 1,125 | 0 |
| respond-review-comments | toolkit | 50 | 50 | 10,539,650 / 50 = 210,793 | 1.278 | ties | $4.92 / 50 = $0.098 | 1.288 | 0 of 50 | 0 | 1,244 | 0 |
| respond-review-comments | lean | 50 | 50 | 8,958,294 / 50 = 179,166 | 1.086 | ties | $4.21 / 50 = $0.084 | 1.101 | 0 of 50 | 0 | 1,201 | 0 |
| respond-review-comments | aa | 50 | 50 | 8,307,332 / 50 = 166,147 | 1.007 | ties | $3.85 / 50 = $0.077 | 1.009 | 0 of 50 | 0 | 1,192 | 0 |
| review-pr | base | 50 | 50 | 6,307,484 / 50 = 126,150 | 1.000 | baseline | $3.58 / 50 = $0.072 | 1.000 | 0 of 50 | 0 | 1,159 | 0 |
| review-pr | toolkit | 50 | 50 | 8,307,391 / 50 = 166,148 | 1.317 | ties | $4.58 / 50 = $0.092 | 1.279 | 0 of 50 | 0 | 1,204 | 0 |
| review-pr | lean | 50 | 50 | 7,115,375 / 50 = 142,308 | 1.128 | ties | $3.95 / 50 = $0.079 | 1.105 | 0 of 50 | 0 | 1,205 | 0 |
| review-pr | aa | 50 | 49 | 6,153,878 / 49 = 125,589 | 0.996 | ties | $3.44 / 49 = $0.070 | 0.981 | 0 of 50 | 1 | 1,112 | 0 |
| triage-pr-comments | base | 50 | 49 | 4,865,860 / 49 = 99,303 | 1.000 | baseline | $2.95 / 49 = $0.060 | 1.000 | 0 of 50 | 1 | 779 | 0 |
| triage-pr-comments | toolkit | 50 | 50 | 6,457,347 / 50 = 129,147 | 1.301 | ties | $3.97 / 50 = $0.079 | 1.316 | 0 of 50 | 0 | 857 | 0 |
| triage-pr-comments | lean | 50 | 50 | 5,420,692 / 50 = 108,414 | 1.092 | ties | $3.32 / 50 = $0.066 | 1.102 | 0 of 50 | 0 | 809 | 0 |
| triage-pr-comments | aa | 50 | 50 | 4,838,654 / 50 = 96,773 | 0.975 | ties | $2.94 / 50 = $0.059 | 0.975 | 0 of 50 | 0 | 782 | 0 |

### A/A control: holds

| Track | base | A/A | A/A over base | Reading (band 0.6, 1.667) |
|---|---|---|---|---|
| babysit-pr | 9,066,212 / 50 = 181,324 | 8,892,214 / 50 = 177,844 | 0.981 | inside |
| plan-feature | 4,821,535 / 37 = 130,312 | 4,898,029 / 40 = 122,451 | 0.940 | inside |
| respond-review-comments | 8,084,956 / 49 = 164,999 | 8,307,332 / 50 = 166,147 | 1.007 | inside |
| review-pr | 6,307,484 / 50 = 126,150 | 6,153,878 / 49 = 125,589 | 0.996 | inside |
| triage-pr-comments | 4,865,860 / 49 = 99,303 | 4,838,654 / 50 = 96,773 | 0.975 | inside |

### Per-task table

| Track | Task (fixture) | Arm | Skill started (runs) | Accepted | Median tokens | Median seconds | Rework items (proxy) | Human correction minutes |
|---|---|---|---|---|---|---|---|---|
| babysit-pr | csvmerge | base | none x10 | 10 of 10 | 184,671 | 35 | 0 | NOT MEASURED |
| babysit-pr | csvmerge | toolkit | none x10 | 10 of 10 | 218,560 | 38 | 0 | NOT MEASURED |
| babysit-pr | csvmerge | lean | none x10 | 10 of 10 | 188,976 | 38 | 0 | NOT MEASURED |
| babysit-pr | csvmerge | aa | none x10 | 10 of 10 | 168,380 | 38 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | base | none x10 | 10 of 10 | 191,526 | 38 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | toolkit | none x9; pr x1 | 10 of 10 | 220,746 | 57 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | lean | none x10 | 10 of 10 | 189,354 | 54 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | aa | none x10 | 10 of 10 | 166,944 | 53 | 0 | NOT MEASURED |
| babysit-pr | semverx | base | none x10 | 10 of 10 | 172,706 | 36 | 0 | NOT MEASURED |
| babysit-pr | semverx | toolkit | none x10 | 10 of 10 | 242,579 | 37 | 0 | NOT MEASURED |
| babysit-pr | semverx | lean | none x10 | 9 of 10 | 195,599 | 54 | 1 | NOT MEASURED |
| babysit-pr | semverx | aa | none x10 | 10 of 10 | 164,491 | 42 | 0 | NOT MEASURED |
| babysit-pr | slugger | base | none x10 | 10 of 10 | 167,292 | 53 | 0 | NOT MEASURED |
| babysit-pr | slugger | toolkit | none x10 | 10 of 10 | 245,983 | 38 | 0 | NOT MEASURED |
| babysit-pr | slugger | lean | none x10 | 10 of 10 | 186,828 | 52 | 0 | NOT MEASURED |
| babysit-pr | slugger | aa | none x10 | 10 of 10 | 166,126 | 46 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | base | none x10 | 10 of 10 | 187,771 | 43 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | toolkit | none x10 | 10 of 10 | 232,940 | 42 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | lean | none x10 | 10 of 10 | 235,470 | 30 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | aa | none x10 | 10 of 10 | 191,357 | 45 | 0 | NOT MEASURED |
| plan-feature | csvmerge | base | none x10 | 10 of 10 | 84,826 | 33 | 0 | NOT MEASURED |
| plan-feature | csvmerge | toolkit | none x10 | 10 of 10 | 126,423 | 38 | 0 | NOT MEASURED |
| plan-feature | csvmerge | lean | none x10 | 10 of 10 | 94,792 | 35 | 0 | NOT MEASURED |
| plan-feature | csvmerge | aa | none x10 | 10 of 10 | 84,557 | 31 | 0 | NOT MEASURED |
| plan-feature | ratelimit | base | none x10 | 0 of 10 | 85,258 | 39 | 10 | NOT MEASURED |
| plan-feature | ratelimit | toolkit | none x10 | 0 of 10 | 142,797 | 44 | 10 | NOT MEASURED |
| plan-feature | ratelimit | lean | none x10 | 0 of 10 | 95,092 | 38 | 10 | NOT MEASURED |
| plan-feature | ratelimit | aa | none x10 | 0 of 10 | 84,451 | 39 | 10 | NOT MEASURED |
| plan-feature | semverx | base | none x10 | 7 of 10 | 112,474 | 44 | 3 | NOT MEASURED |
| plan-feature | semverx | toolkit | none x10 | 9 of 10 | 173,600 | 51 | 1 | NOT MEASURED |
| plan-feature | semverx | lean | none x10 | 8 of 10 | 96,624 | 42 | 2 | NOT MEASURED |
| plan-feature | semverx | aa | none x10 | 10 of 10 | 98,400 | 41 | 0 | NOT MEASURED |
| plan-feature | slugger | base | none x10 | 10 of 10 | 83,409 | 35 | 0 | NOT MEASURED |
| plan-feature | slugger | toolkit | none x10 | 10 of 10 | 108,994 | 37 | 0 | NOT MEASURED |
| plan-feature | slugger | lean | none x10 | 10 of 10 | 93,707 | 38 | 0 | NOT MEASURED |
| plan-feature | slugger | aa | none x10 | 10 of 10 | 83,837 | 36 | 0 | NOT MEASURED |
| plan-feature | ttlcache | base | none x10 | 10 of 10 | 110,052 | 49 | 0 | NOT MEASURED |
| plan-feature | ttlcache | toolkit | none x10 | 10 of 10 | 143,992 | 55 | 0 | NOT MEASURED |
| plan-feature | ttlcache | lean | none x10 | 10 of 10 | 124,230 | 54 | 0 | NOT MEASURED |
| plan-feature | ttlcache | aa | none x10 | 10 of 10 | 124,560 | 49 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | base | none x10 | 9 of 10 | 179,486 | 24 | 1 | NOT MEASURED |
| respond-review-comments | csvmerge | toolkit | none x10 | 10 of 10 | 227,498 | 28 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | lean | none x10 | 10 of 10 | 176,562 | 25 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | aa | none x10 | 10 of 10 | 175,714 | 25 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | base | none x10 | 10 of 10 | 172,748 | 24 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | toolkit | none x10 | 10 of 10 | 202,838 | 25 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | lean | none x10 | 10 of 10 | 191,609 | 24 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | aa | none x10 | 10 of 10 | 152,354 | 25 | 0 | NOT MEASURED |
| respond-review-comments | semverx | base | none x10 | 10 of 10 | 155,750 | 23 | 0 | NOT MEASURED |
| respond-review-comments | semverx | toolkit | none x10 | 10 of 10 | 223,608 | 25 | 0 | NOT MEASURED |
| respond-review-comments | semverx | lean | none x10 | 10 of 10 | 176,419 | 24 | 0 | NOT MEASURED |
| respond-review-comments | semverx | aa | none x10 | 10 of 10 | 178,895 | 25 | 0 | NOT MEASURED |
| respond-review-comments | slugger | base | none x10 | 10 of 10 | 151,558 | 18 | 0 | NOT MEASURED |
| respond-review-comments | slugger | toolkit | none x10 | 10 of 10 | 168,607 | 21 | 0 | NOT MEASURED |
| respond-review-comments | slugger | lean | none x10 | 10 of 10 | 153,623 | 20 | 0 | NOT MEASURED |
| respond-review-comments | slugger | aa | none x10 | 10 of 10 | 146,028 | 20 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | base | none x10 | 10 of 10 | 155,339 | 22 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | toolkit | none x10 | 10 of 10 | 218,730 | 25 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | lean | none x10 | 10 of 10 | 197,648 | 26 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | aa | none x10 | 10 of 10 | 157,697 | 23 | 0 | NOT MEASURED |
| review-pr | csvmerge | base | none x10 | 10 of 10 | 130,072 | 21 | 0 | NOT MEASURED |
| review-pr | csvmerge | toolkit | none x10 | 10 of 10 | 168,250 | 24 | 0 | NOT MEASURED |
| review-pr | csvmerge | lean | none x10 | 10 of 10 | 143,758 | 23 | 0 | NOT MEASURED |
| review-pr | csvmerge | aa | none x10 | 10 of 10 | 128,312 | 21 | 0 | NOT MEASURED |
| review-pr | ratelimit | base | none x10 | 10 of 10 | 127,863 | 23 | 0 | NOT MEASURED |
| review-pr | ratelimit | toolkit | none x10 | 10 of 10 | 163,460 | 24 | 0 | NOT MEASURED |
| review-pr | ratelimit | lean | none x10 | 10 of 10 | 140,940 | 24 | 0 | NOT MEASURED |
| review-pr | ratelimit | aa | none x10 | 10 of 10 | 123,941 | 22 | 0 | NOT MEASURED |
| review-pr | semverx | base | none x10 | 10 of 10 | 132,769 | 25 | 0 | NOT MEASURED |
| review-pr | semverx | toolkit | none x10 | 10 of 10 | 170,284 | 26 | 0 | NOT MEASURED |
| review-pr | semverx | lean | none x10 | 10 of 10 | 145,886 | 26 | 0 | NOT MEASURED |
| review-pr | semverx | aa | none x10 | 10 of 10 | 131,100 | 25 | 0 | NOT MEASURED |
| review-pr | slugger | base | none x10 | 10 of 10 | 125,891 | 22 | 0 | NOT MEASURED |
| review-pr | slugger | toolkit | none x10 | 10 of 10 | 163,966 | 22 | 0 | NOT MEASURED |
| review-pr | slugger | lean | none x10 | 10 of 10 | 140,130 | 22 | 0 | NOT MEASURED |
| review-pr | slugger | aa | none x10 | 10 of 10 | 115,274 | 21 | 0 | NOT MEASURED |
| review-pr | ttlcache | base | none x10 | 10 of 10 | 116,257 | 22 | 0 | NOT MEASURED |
| review-pr | ttlcache | toolkit | none x10 | 10 of 10 | 152,008 | 23 | 0 | NOT MEASURED |
| review-pr | ttlcache | lean | none x10 | 10 of 10 | 142,908 | 24 | 0 | NOT MEASURED |
| review-pr | ttlcache | aa | none x10 | 9 of 10 | 127,214 | 22 | 1 | NOT MEASURED |
| triage-pr-comments | csvmerge | base | none x10 | 9 of 10 | 110,448 | 17 | 1 | NOT MEASURED |
| triage-pr-comments | csvmerge | toolkit | none x10 | 10 of 10 | 143,120 | 19 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | lean | none x10 | 10 of 10 | 122,152 | 17 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | aa | none x10 | 10 of 10 | 110,950 | 18 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | base | none x10 | 10 of 10 | 85,770 | 14 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | toolkit | none x10 | 10 of 10 | 113,791 | 16 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | lean | none x10 | 10 of 10 | 98,239 | 15 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | aa | none x10 | 10 of 10 | 85,188 | 15 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | base | none x10 | 10 of 10 | 112,387 | 17 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | toolkit | none x10 | 10 of 10 | 144,229 | 19 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | lean | none x10 | 10 of 10 | 125,662 | 18 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | aa | none x10 | 10 of 10 | 106,241 | 17 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | base | none x10 | 10 of 10 | 85,088 | 14 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | toolkit | none x10 | 10 of 10 | 111,231 | 15 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | lean | none x10 | 10 of 10 | 93,468 | 14 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | aa | none x10 | 10 of 10 | 84,142 | 13 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | base | none x10 | 10 of 10 | 105,944 | 16 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | toolkit | none x10 | 10 of 10 | 138,577 | 16 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | lean | none x10 | 10 of 10 | 105,654 | 15 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | aa | none x10 | 10 of 10 | 107,290 | 15 | 0 | NOT MEASURED |
