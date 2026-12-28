# Code-review catch rate

Model `claude-sonnet-5-6` via `claude-cli`, run 2026-12-26, 32 entries x 1 trial(s). Calls: 32. Output tokens: 97477. Cost: gateway at 127.0.0.1:8319 decides the bill; dollars not reported.

| Measure | Result (95 percent Wilson interval) |
|---|---|
| Caught in top 5 (same file and class) | 19/32 (59%, CI 42% to 74%) |
| Same file in top 5 (class ignored) | 28/32 (88%, CI 72% to 95%) |

Reviews with no findings: 2. Errored calls (not counted in n): 0.

| Defect class | Caught |
|---|---|
| concurrency | 1/2 (50%, CI 9% to 91%) |
| config-wiring | 0/1 (0%, CI 0% to 79%) |
| edge-case | 7/8 (88%, CI 53% to 98%) |
| error-handling | 1/4 (25%, CI 5% to 70%) |
| logic-error | 5/9 (56%, CI 27% to 81%) |
| resource-handling | 0/1 (0%, CI 0% to 79%) |
| security | 1/2 (50%, CI 9% to 91%) |
| test-defect | 4/5 (80%, CI 38% to 96%) |

| Entry | Class | Caught | Near miss | No findings |
|---|---|---|---|---|
| CR01 | logic-error | 0/1 | 1 | 0 |
| CR02 | error-handling | 0/1 | 0 | 0 |
| CR03 | edge-case | 0/1 | 1 | 0 |
| CR04 | edge-case | 1/1 | 0 | 0 |
| CR05 | resource-handling | 0/1 | 0 | 1 |
| CR06 | edge-case | 1/1 | 0 | 0 |
| CR07 | logic-error | 1/1 | 0 | 0 |
| CR08 | logic-error | 1/1 | 0 | 0 |
| CR09 | test-defect | 0/1 | 1 | 0 |
| CR10 | logic-error | 1/1 | 0 | 0 |
| CR11 | error-handling | 0/1 | 1 | 0 |
| CR12 | error-handling | 1/1 | 0 | 0 |
| CR13 | error-handling | 0/1 | 1 | 0 |
| CR14 | edge-case | 1/1 | 0 | 0 |
| CR15 | logic-error | 1/1 | 0 | 0 |
| CR16 | test-defect | 1/1 | 0 | 0 |
| CR17 | logic-error | 0/1 | 1 | 0 |
| CR18 | security | 1/1 | 0 | 0 |
| CR19 | edge-case | 1/1 | 0 | 0 |
| CR20 | test-defect | 1/1 | 0 | 0 |
| CR21 | edge-case | 1/1 | 0 | 0 |
| CR22 | edge-case | 1/1 | 0 | 0 |
| CR23 | logic-error | 0/1 | 0 | 1 |
| CR24 | test-defect | 1/1 | 0 | 0 |
| CR25 | security | 0/1 | 1 | 0 |
| CR26 | logic-error | 0/1 | 1 | 0 |
| CR27 | concurrency | 1/1 | 0 | 0 |
| CR28 | logic-error | 1/1 | 0 | 0 |
| CR29 | edge-case | 1/1 | 0 | 0 |
| CR30 | test-defect | 1/1 | 0 | 0 |
| CR31 | config-wiring | 0/1 | 0 | 0 |
| CR32 | concurrency | 0/1 | 1 | 0 |
