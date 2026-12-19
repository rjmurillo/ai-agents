# Workflow value: toolkit against base on daily non-bug-fix tasks: splits

Protocol frozen at commit 110cf2e144. Arm commit e5aa2497f9. Date 2026-12-15.

## Verdict per task tag

Each scored task carries one tag, registered in `splits.json` before the scored runs:

- `procedure`: The toolkit restates a codifiable best practice the base model can already follow. Tasks with this tag: babysit-pr (5), plan-feature (5).
- `judgment`: The toolkit supplies when, why, or which: a selection or a decision in context. Tasks with this tag: respond-review-comments (5), review-pr (5), triage-pr-comments (5).

Two raters tagged every task. They gave the same tag to 22 tasks out of 25. Each difference has a written resolution in `splits.json`.

Reading rule: a toolkit win on `procedure` tasks is weak evidence for the release, because the base model absorbs that value. A win on `judgment` tasks is the release-grade evidence. The release gate line below comes from the `judgment` split.

### toolkit against base, by task tag

| Task tag | claude | codex |
|---|---|---|
| judgment | toolkit ties (ratio 1.299) | toolkit loses (ratio 2.162) |
| procedure | toolkit ties (ratio 1.311) | toolkit loses (ratio 3.439) |

### lean against base, by task tag

| Task tag | claude |
|---|---|
| judgment | lean ties (ratio 1.093) |
| procedure | lean ties (ratio 1.094) |

Release gate: not met. The toolkit arm wins on neither `judgment` nor `procedure` tasks. It loses on `judgment` tasks on codex. The `judgment` tracks of the toolkit arm on claude: respond-review-comments ties, review-pr ties, triage-pr-comments ties. The `judgment` tracks of the toolkit arm on codex: respond-review-comments loses, review-pr loses, triage-pr-comments loses. The `judgment` tracks of the lean arm on claude: respond-review-comments ties, review-pr ties, triage-pr-comments ties. Under the second rater's tags the `judgment` reading is claude ties; codex loses.

### claude: cost per accepted outcome, by task tag

| Task tag | Arm | Runs | Accepted | Tokens / accepted = tokens per accepted outcome | Ratio to base | Reading | CLI dollars per accepted outcome | Dollar ratio to base | Runs with a skill start | Rework items | Seconds | Runs with no usage record |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| judgment | base | 150 | 147 | 19,196,551 / 147 = 130,589 | 1.000 | baseline | $10.23 / 147 = $0.070 | 1.000 | 0 of 150 | 3 | 3,059 | 0 |
| judgment | toolkit | 150 | 148 | 25,098,039 / 148 = 169,581 | 1.299 | ties | $13.49 / 148 = $0.091 | 1.310 | 1 of 150 | 2 | 3,260 | 0 |
| judgment | lean | 150 | 150 | 21,415,925 / 150 = 142,773 | 1.093 | ties | $11.46 / 150 = $0.076 | 1.098 | 0 of 150 | 0 | 3,199 | 0 |
| judgment | aa | 150 | 149 | 19,012,367 / 149 = 127,600 | 0.977 | ties | $10.21 / 149 = $0.069 | 0.985 | 0 of 150 | 1 | 3,135 | 0 |
| procedure | base | 100 | 86 | 13,940,895 / 86 = 162,103 | 1.000 | baseline | $7.91 / 86 = $0.092 | 1.000 | 0 of 100 | 14 | 4,185 | 0 |
| procedure | toolkit | 100 | 87 | 18,492,786 / 87 = 212,561 | 1.311 | ties | $10.27 / 87 = $0.118 | 1.284 | 0 of 100 | 13 | 4,405 | 0 |
| procedure | lean | 100 | 88 | 15,609,016 / 88 = 177,375 | 1.094 | ties | $8.81 / 88 = $0.100 | 1.088 | 0 of 100 | 12 | 4,261 | 0 |
| procedure | aa | 100 | 85 | 13,512,490 / 85 = 158,970 | 0.981 | ties | $7.82 / 85 = $0.092 | 1.000 | 0 of 100 | 15 | 4,203 | 0 |

### claude: A/A by task tag (not the registered control): holds

The registered A/A control is per track. This table applies the same rule and band to the pooled runs of each tag. It is for information: a reading outside the band here does not void the scored runs, and the band was not sized for these larger cells.

| Task tag | base | A/A | A/A over base | Reading (band 0.6, 1.667) |
|---|---|---|---|---|
| judgment | 19,196,551 / 147 = 130,589 | 19,012,367 / 149 = 127,600 | 0.977 | inside |
| procedure | 13,940,895 / 86 = 162,103 | 13,512,490 / 85 = 158,970 | 0.981 | inside |

### codex: cost per accepted outcome, by task tag

| Task tag | Arm | Runs | Accepted | Tokens / accepted = tokens per accepted outcome | Ratio to base | Reading | CLI dollars per accepted outcome | Dollar ratio to base | Runs with a skill start | Rework items | Seconds | Runs with no usage record |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| judgment | base | 150 | 150 | 16,386,654 / 150 = 109,244 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 150 | 0 | 6,184 | 0 |
| judgment | toolkit | 150 | 150 | 35,424,954 / 150 = 236,166 | 2.162 | loses | NOT MEASURED | n/a | 140 of 150 | 0 | 7,783 | 0 |
| judgment | aa | 150 | 150 | 16,435,789 / 150 = 109,572 | 1.003 | ties | NOT MEASURED | n/a | 0 of 150 | 0 | 6,139 | 0 |
| procedure | base | 100 | 79 | 10,404,603 / 79 = 131,704 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 100 | 21 | 4,099 | 0 |
| procedure | toolkit | 100 | 77 | 34,871,091 / 77 = 452,871 | 3.439 | loses | NOT MEASURED | n/a | 99 of 100 | 23 | 6,991 | 0 |
| procedure | aa | 100 | 77 | 10,919,542 / 77 = 141,812 | 1.077 | ties | NOT MEASURED | n/a | 0 of 100 | 23 | 4,346 | 0 |

### codex: A/A by task tag (not the registered control): holds

The registered A/A control is per track. This table applies the same rule and band to the pooled runs of each tag. It is for information: a reading outside the band here does not void the scored runs, and the band was not sized for these larger cells.

| Task tag | base | A/A | A/A over base | Reading (band 0.6, 1.667) |
|---|---|---|---|---|
| judgment | 16,386,654 / 150 = 109,244 | 16,435,789 / 150 = 109,572 | 1.003 | inside |
| procedure | 10,404,603 / 79 = 131,704 | 10,919,542 / 77 = 141,812 | 1.077 | inside |

## Corrections by type, per arm

Human correction minutes are `NOT MEASURED`: no human reads an unattended run. The registered proxy counts the corrections that a human owes after each scored run, by type, from the frozen mapping in `splits.json`. An accepted run is one `approval-only`. Each failed check and each rubric item that the judge failed is one `procedure-fix` or one `technical-or-system-decision`. A run that is void, or that is not accepted with no failed item on record, is one `unclassified`. A rubric item with no judge result adds no correction here. So these counts can be lower than the rework items of the track tables, which count such an item as failed.

Reading rule: an arm that lowers corrections by turning the human into an approver is not a win. An arm that removes `procedure-fix` corrections and leaves the `technical-or-system-decision` corrections with the human is the win.

| Harness | Arm | Runs | approval-only (runs) | procedure-fix (failed items) | technical-or-system-decision (failed items) | unclassified (runs) | Correction minutes |
|---|---|---|---|---|---|---|---|
| claude | aa | 250 | 234 | 0 | 16 | 0 | NOT MEASURED |
| claude | base | 250 | 233 | 0 | 17 | 0 | NOT MEASURED |
| claude | lean | 250 | 238 | 0 | 12 | 0 | NOT MEASURED |
| claude | toolkit | 250 | 235 | 0 | 15 | 0 | NOT MEASURED |
| codex | aa | 250 | 227 | 3 | 20 | 0 | NOT MEASURED |
| codex | base | 250 | 229 | 1 | 20 | 0 | NOT MEASURED |
| codex | toolkit | 250 | 227 | 3 | 20 | 0 | NOT MEASURED |
