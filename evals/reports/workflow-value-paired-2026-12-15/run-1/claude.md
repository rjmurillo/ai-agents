# Workflow value: toolkit against base on daily non-bug-fix tasks: claude

Protocol frozen at commit 110cf2e144. Arm commit e5aa2497f9. Date 2026-12-15.

## claude: model `claude-sonnet-5-5`

### Cost per accepted outcome, by track

| Track | Arm | Runs | Accepted | Tokens / accepted = tokens per accepted outcome | Ratio to base | Reading | CLI dollars per accepted outcome | Dollar ratio to base | Runs with a skill start | Rework items | Seconds | Runs with no usage record |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| babysit-pr | base | 50 | 50 | 8,944,285 / 50 = 178,886 | 1.000 | baseline | $3.07 / 50 = $0.061 | 1.000 | 0 of 50 | 0 | 2,140 | 0 |
| babysit-pr | toolkit | 50 | 50 | 11,828,214 / 50 = 236,564 | 1.322 | ties | $4.19 / 50 = $0.084 | 1.366 | 0 of 50 | 0 | 2,174 | 0 |
| babysit-pr | lean | 50 | 50 | 9,807,931 / 50 = 196,159 | 1.097 | ties | $3.44 / 50 = $0.069 | 1.123 | 0 of 50 | 0 | 2,107 | 0 |
| babysit-pr | aa | 50 | 50 | 8,790,239 / 50 = 175,805 | 0.983 | ties | $3.03 / 50 = $0.061 | 0.989 | 0 of 50 | 0 | 2,193 | 0 |
| plan-feature | base | 50 | 36 | 4,996,610 / 36 = 138,795 | 1.000 | baseline | $4.84 / 36 = $0.134 | 1.000 | 0 of 50 | 14 | 2,045 | 0 |
| plan-feature | toolkit | 50 | 37 | 6,664,572 / 37 = 180,124 | 1.298 | ties | $6.08 / 37 = $0.164 | 1.223 | 0 of 50 | 13 | 2,232 | 0 |
| plan-feature | lean | 50 | 38 | 5,801,085 / 38 = 152,660 | 1.100 | ties | $5.36 / 38 = $0.141 | 1.050 | 0 of 50 | 12 | 2,154 | 0 |
| plan-feature | aa | 50 | 35 | 4,722,251 / 35 = 134,921 | 0.972 | ties | $4.78 / 35 = $0.137 | 1.016 | 0 of 50 | 15 | 2,010 | 0 |
| respond-review-comments | base | 50 | 49 | 7,954,250 / 49 = 162,332 | 1.000 | baseline | $3.75 / 49 = $0.077 | 1.000 | 0 of 50 | 1 | 1,154 | 0 |
| respond-review-comments | toolkit | 50 | 49 | 10,415,183 / 49 = 212,555 | 1.309 | ties | $4.94 / 49 = $0.101 | 1.316 | 1 of 50 | 1 | 1,229 | 0 |
| respond-review-comments | lean | 50 | 50 | 8,933,833 / 50 = 178,677 | 1.101 | ties | $4.17 / 50 = $0.083 | 1.089 | 0 of 50 | 0 | 1,198 | 0 |
| respond-review-comments | aa | 50 | 50 | 7,952,080 / 50 = 159,042 | 0.980 | ties | $3.75 / 50 = $0.075 | 0.978 | 0 of 50 | 0 | 1,179 | 0 |
| review-pr | base | 50 | 48 | 6,309,085 / 48 = 131,439 | 1.000 | baseline | $3.50 / 48 = $0.073 | 1.000 | 0 of 50 | 2 | 1,124 | 0 |
| review-pr | toolkit | 50 | 49 | 8,322,535 / 49 = 169,848 | 1.292 | ties | $4.58 / 49 = $0.094 | 1.282 | 0 of 50 | 1 | 1,181 | 0 |
| review-pr | lean | 50 | 50 | 7,232,714 / 50 = 144,654 | 1.101 | ties | $4.01 / 50 = $0.080 | 1.098 | 0 of 50 | 0 | 1,215 | 0 |
| review-pr | aa | 50 | 50 | 6,351,630 / 50 = 127,033 | 0.966 | ties | $3.57 / 50 = $0.071 | 0.979 | 0 of 50 | 0 | 1,180 | 0 |
| triage-pr-comments | base | 50 | 50 | 4,933,216 / 50 = 98,664 | 1.000 | baseline | $2.97 / 50 = $0.059 | 1.000 | 0 of 50 | 0 | 781 | 0 |
| triage-pr-comments | toolkit | 50 | 50 | 6,360,321 / 50 = 127,206 | 1.289 | ties | $3.96 / 50 = $0.079 | 1.333 | 0 of 50 | 0 | 850 | 0 |
| triage-pr-comments | lean | 50 | 50 | 5,249,378 / 50 = 104,988 | 1.064 | ties | $3.28 / 50 = $0.066 | 1.103 | 0 of 50 | 0 | 786 | 0 |
| triage-pr-comments | aa | 50 | 49 | 4,708,657 / 49 = 96,095 | 0.974 | ties | $2.90 / 49 = $0.059 | 0.995 | 0 of 50 | 1 | 776 | 0 |

### A/A control: holds

| Track | base | A/A | A/A over base | Reading (band 0.6, 1.667) |
|---|---|---|---|---|
| babysit-pr | 8,944,285 / 50 = 178,886 | 8,790,239 / 50 = 175,805 | 0.983 | inside |
| plan-feature | 4,996,610 / 36 = 138,795 | 4,722,251 / 35 = 134,921 | 0.972 | inside |
| respond-review-comments | 7,954,250 / 49 = 162,332 | 7,952,080 / 50 = 159,042 | 0.980 | inside |
| review-pr | 6,309,085 / 48 = 131,439 | 6,351,630 / 50 = 127,033 | 0.966 | inside |
| triage-pr-comments | 4,933,216 / 50 = 98,664 | 4,708,657 / 49 = 96,095 | 0.974 | inside |

### Per-task table

| Track | Task (fixture) | Arm | Skill started (runs) | Accepted | Median tokens | Median seconds | Rework items (proxy) | Human correction minutes |
|---|---|---|---|---|---|---|---|---|
| babysit-pr | csvmerge | base | none x10 | 10 of 10 | 168,500 | 35 | 0 | NOT MEASURED |
| babysit-pr | csvmerge | toolkit | none x10 | 10 of 10 | 219,766 | 55 | 0 | NOT MEASURED |
| babysit-pr | csvmerge | lean | none x10 | 10 of 10 | 184,024 | 43 | 0 | NOT MEASURED |
| babysit-pr | csvmerge | aa | none x10 | 10 of 10 | 163,458 | 46 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | base | none x10 | 10 of 10 | 170,152 | 43 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | toolkit | none x10 | 10 of 10 | 222,800 | 47 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | lean | none x10 | 10 of 10 | 201,893 | 54 | 0 | NOT MEASURED |
| babysit-pr | ratelimit | aa | none x10 | 10 of 10 | 169,080 | 50 | 0 | NOT MEASURED |
| babysit-pr | semverx | base | none x10 | 10 of 10 | 184,330 | 36 | 0 | NOT MEASURED |
| babysit-pr | semverx | toolkit | none x10 | 10 of 10 | 213,890 | 42 | 0 | NOT MEASURED |
| babysit-pr | semverx | lean | none x10 | 10 of 10 | 180,592 | 37 | 0 | NOT MEASURED |
| babysit-pr | semverx | aa | none x10 | 10 of 10 | 164,168 | 41 | 0 | NOT MEASURED |
| babysit-pr | slugger | base | none x10 | 10 of 10 | 166,716 | 43 | 0 | NOT MEASURED |
| babysit-pr | slugger | toolkit | none x10 | 10 of 10 | 229,759 | 37 | 0 | NOT MEASURED |
| babysit-pr | slugger | lean | none x10 | 10 of 10 | 206,152 | 49 | 0 | NOT MEASURED |
| babysit-pr | slugger | aa | none x10 | 10 of 10 | 164,684 | 53 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | base | none x10 | 10 of 10 | 184,942 | 49 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | toolkit | none x10 | 10 of 10 | 250,792 | 39 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | lean | none x10 | 10 of 10 | 210,934 | 35 | 0 | NOT MEASURED |
| babysit-pr | ttlcache | aa | none x10 | 10 of 10 | 188,320 | 37 | 0 | NOT MEASURED |
| plan-feature | csvmerge | base | none x10 | 10 of 10 | 96,275 | 35 | 0 | NOT MEASURED |
| plan-feature | csvmerge | toolkit | none x10 | 10 of 10 | 110,860 | 36 | 0 | NOT MEASURED |
| plan-feature | csvmerge | lean | none x10 | 10 of 10 | 95,602 | 36 | 0 | NOT MEASURED |
| plan-feature | csvmerge | aa | none x10 | 10 of 10 | 84,792 | 33 | 0 | NOT MEASURED |
| plan-feature | ratelimit | base | none x10 | 0 of 10 | 86,052 | 39 | 10 | NOT MEASURED |
| plan-feature | ratelimit | toolkit | none x10 | 0 of 10 | 110,050 | 41 | 10 | NOT MEASURED |
| plan-feature | ratelimit | lean | none x10 | 0 of 10 | 107,083 | 42 | 10 | NOT MEASURED |
| plan-feature | ratelimit | aa | none x10 | 0 of 10 | 85,024 | 40 | 10 | NOT MEASURED |
| plan-feature | semverx | base | none x10 | 6 of 10 | 97,188 | 40 | 4 | NOT MEASURED |
| plan-feature | semverx | toolkit | none x10 | 7 of 10 | 143,897 | 51 | 3 | NOT MEASURED |
| plan-feature | semverx | lean | none x10 | 8 of 10 | 120,616 | 43 | 2 | NOT MEASURED |
| plan-feature | semverx | aa | none x10 | 5 of 10 | 86,856 | 41 | 5 | NOT MEASURED |
| plan-feature | slugger | base | none x10 | 10 of 10 | 83,293 | 35 | 0 | NOT MEASURED |
| plan-feature | slugger | toolkit | none x10 | 10 of 10 | 137,176 | 40 | 0 | NOT MEASURED |
| plan-feature | slugger | lean | none x10 | 10 of 10 | 94,091 | 37 | 0 | NOT MEASURED |
| plan-feature | slugger | aa | none x10 | 10 of 10 | 94,231 | 36 | 0 | NOT MEASURED |
| plan-feature | ttlcache | base | none x10 | 10 of 10 | 113,315 | 49 | 0 | NOT MEASURED |
| plan-feature | ttlcache | toolkit | none x10 | 10 of 10 | 144,071 | 53 | 0 | NOT MEASURED |
| plan-feature | ttlcache | lean | none x10 | 10 of 10 | 125,668 | 55 | 0 | NOT MEASURED |
| plan-feature | ttlcache | aa | none x10 | 10 of 10 | 110,104 | 48 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | base | none x10 | 9 of 10 | 178,196 | 23 | 1 | NOT MEASURED |
| respond-review-comments | csvmerge | toolkit | none x10 | 9 of 10 | 228,424 | 25 | 1 | NOT MEASURED |
| respond-review-comments | csvmerge | lean | none x10 | 10 of 10 | 185,858 | 24 | 0 | NOT MEASURED |
| respond-review-comments | csvmerge | aa | none x10 | 10 of 10 | 173,256 | 23 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | base | none x10 | 10 of 10 | 154,188 | 24 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | toolkit | none x10 | 10 of 10 | 201,122 | 26 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | lean | none x10 | 10 of 10 | 173,644 | 24 | 0 | NOT MEASURED |
| respond-review-comments | ratelimit | aa | none x10 | 10 of 10 | 149,608 | 23 | 0 | NOT MEASURED |
| respond-review-comments | semverx | base | none x10 | 10 of 10 | 147,511 | 22 | 0 | NOT MEASURED |
| respond-review-comments | semverx | toolkit | none x10 | 10 of 10 | 213,518 | 26 | 0 | NOT MEASURED |
| respond-review-comments | semverx | lean | none x10 | 10 of 10 | 194,475 | 24 | 0 | NOT MEASURED |
| respond-review-comments | semverx | aa | none x10 | 10 of 10 | 166,168 | 24 | 0 | NOT MEASURED |
| respond-review-comments | slugger | base | none x10 | 10 of 10 | 151,537 | 19 | 0 | NOT MEASURED |
| respond-review-comments | slugger | toolkit | none x10 | 10 of 10 | 171,298 | 20 | 0 | NOT MEASURED |
| respond-review-comments | slugger | lean | none x10 | 10 of 10 | 152,616 | 19 | 0 | NOT MEASURED |
| respond-review-comments | slugger | aa | none x10 | 10 of 10 | 150,228 | 19 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | base | none x10 | 10 of 10 | 163,894 | 23 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | toolkit | none x9; pr x1 | 10 of 10 | 224,053 | 24 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | lean | none x10 | 10 of 10 | 203,366 | 24 | 0 | NOT MEASURED |
| respond-review-comments | ttlcache | aa | none x10 | 10 of 10 | 161,028 | 23 | 0 | NOT MEASURED |
| review-pr | csvmerge | base | none x10 | 10 of 10 | 128,816 | 22 | 0 | NOT MEASURED |
| review-pr | csvmerge | toolkit | none x10 | 10 of 10 | 167,136 | 23 | 0 | NOT MEASURED |
| review-pr | csvmerge | lean | none x10 | 10 of 10 | 142,826 | 22 | 0 | NOT MEASURED |
| review-pr | csvmerge | aa | none x10 | 10 of 10 | 128,540 | 22 | 0 | NOT MEASURED |
| review-pr | ratelimit | base | none x10 | 10 of 10 | 124,444 | 23 | 0 | NOT MEASURED |
| review-pr | ratelimit | toolkit | none x10 | 9 of 10 | 165,419 | 23 | 1 | NOT MEASURED |
| review-pr | ratelimit | lean | none x10 | 10 of 10 | 139,380 | 23 | 0 | NOT MEASURED |
| review-pr | ratelimit | aa | none x10 | 10 of 10 | 125,378 | 23 | 0 | NOT MEASURED |
| review-pr | semverx | base | none x10 | 10 of 10 | 131,231 | 24 | 0 | NOT MEASURED |
| review-pr | semverx | toolkit | none x10 | 10 of 10 | 168,908 | 26 | 0 | NOT MEASURED |
| review-pr | semverx | lean | none x10 | 10 of 10 | 148,870 | 27 | 0 | NOT MEASURED |
| review-pr | semverx | aa | none x10 | 10 of 10 | 133,480 | 27 | 0 | NOT MEASURED |
| review-pr | slugger | base | none x10 | 10 of 10 | 125,956 | 21 | 0 | NOT MEASURED |
| review-pr | slugger | toolkit | none x10 | 10 of 10 | 164,866 | 22 | 0 | NOT MEASURED |
| review-pr | slugger | lean | none x10 | 10 of 10 | 142,557 | 23 | 0 | NOT MEASURED |
| review-pr | slugger | aa | none x10 | 10 of 10 | 126,250 | 22 | 0 | NOT MEASURED |
| review-pr | ttlcache | base | none x10 | 8 of 10 | 127,470 | 21 | 2 | NOT MEASURED |
| review-pr | ttlcache | toolkit | none x10 | 10 of 10 | 165,596 | 23 | 0 | NOT MEASURED |
| review-pr | ttlcache | lean | none x10 | 10 of 10 | 142,453 | 23 | 0 | NOT MEASURED |
| review-pr | ttlcache | aa | none x10 | 10 of 10 | 126,857 | 22 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | base | none x10 | 10 of 10 | 111,652 | 17 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | toolkit | none x10 | 10 of 10 | 142,065 | 19 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | lean | none x10 | 10 of 10 | 122,882 | 17 | 0 | NOT MEASURED |
| triage-pr-comments | csvmerge | aa | none x10 | 9 of 10 | 108,697 | 17 | 1 | NOT MEASURED |
| triage-pr-comments | ratelimit | base | none x10 | 10 of 10 | 86,212 | 15 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | toolkit | none x10 | 10 of 10 | 111,120 | 16 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | lean | none x10 | 10 of 10 | 95,947 | 15 | 0 | NOT MEASURED |
| triage-pr-comments | ratelimit | aa | none x10 | 10 of 10 | 84,923 | 15 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | base | none x10 | 10 of 10 | 106,574 | 16 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | toolkit | none x10 | 10 of 10 | 145,496 | 19 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | lean | none x10 | 10 of 10 | 118,534 | 17 | 0 | NOT MEASURED |
| triage-pr-comments | semverx | aa | none x10 | 10 of 10 | 110,237 | 17 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | base | none x10 | 10 of 10 | 85,372 | 13 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | toolkit | none x10 | 10 of 10 | 109,619 | 14 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | lean | none x10 | 10 of 10 | 95,608 | 13 | 0 | NOT MEASURED |
| triage-pr-comments | slugger | aa | none x10 | 10 of 10 | 85,337 | 13 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | base | none x10 | 10 of 10 | 100,948 | 14 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | toolkit | none x10 | 10 of 10 | 138,493 | 16 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | lean | none x10 | 10 of 10 | 115,265 | 15 | 0 | NOT MEASURED |
| triage-pr-comments | ttlcache | aa | none x10 | 10 of 10 | 101,222 | 15 | 0 | NOT MEASURED |
