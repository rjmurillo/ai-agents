# adr-review catch rate

Model: claude-sonnet-5-6. Trials per cell: 1. Entries: 20.

## Arm: unassisted

| Role | Mentioned | Flagged | Blocked | Errors |
|---|---|---|---|---|
| architect | 10/20 (50%, CI 30% to 70%) | 3/20 (15%, CI 5% to 36%) | 2/20 (10%, CI 3% to 30%) | 0 |
| critic | 12/20 (60%, CI 39% to 78%) | 4/20 (20%, CI 8% to 42%) | 4/20 (20%, CI 8% to 42%) | 0 |
| independent-thinker | 13/20 (65%, CI 43% to 82%) | 4/20 (20%, CI 8% to 42%) | 4/20 (20%, CI 8% to 42%) | 0 |
| security | 12/20 (60%, CI 39% to 78%) | 3/20 (15%, CI 5% to 36%) | 1/20 (5%, CI 1% to 24%) | 0 |
| analyst | 9/20 (45%, CI 26% to 66%) | 2/20 (10%, CI 3% to 30%) | 0/20 (0%, CI 0% to 16%) | 0 |
| high-level-advisor | 8/20 (40%, CI 22% to 61%) | 4/20 (20%, CI 8% to 42%) | 3/20 (15%, CI 5% to 36%) | 0 |
| any role | 17/20 (85%, CI 64% to 95%) | 9/20 (45%, CI 26% to 66%) | 9/20 (45%, CI 26% to 66%) | |

## Arm: assisted

| Role | Mentioned | Flagged | Blocked | Errors |
|---|---|---|---|---|
| architect | 3/5 (60%, CI 23% to 88%) | 2/5 (40%, CI 12% to 77%) | 2/5 (40%, CI 12% to 77%) | 0 |
| critic | 4/5 (80%, CI 38% to 96%) | 2/5 (40%, CI 12% to 77%) | 2/5 (40%, CI 12% to 77%) | 0 |
| independent-thinker | 4/5 (80%, CI 38% to 96%) | 1/5 (20%, CI 4% to 62%) | 1/5 (20%, CI 4% to 62%) | 0 |
| security | 4/5 (80%, CI 38% to 96%) | 2/5 (40%, CI 12% to 77%) | 2/5 (40%, CI 12% to 77%) | 0 |
| analyst | 4/5 (80%, CI 38% to 96%) | 2/5 (40%, CI 12% to 77%) | 2/5 (40%, CI 12% to 77%) | 0 |
| high-level-advisor | 3/5 (60%, CI 23% to 88%) | 1/5 (20%, CI 4% to 62%) | 1/5 (20%, CI 4% to 62%) | 0 |
| any role | 4/5 (80%, CI 38% to 96%) | 3/5 (60%, CI 23% to 88%) | 3/5 (60%, CI 23% to 88%) | |
