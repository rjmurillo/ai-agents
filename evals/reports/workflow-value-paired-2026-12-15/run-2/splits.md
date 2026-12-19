# Workflow value: toolkit against base on daily non-bug-fix tasks: splits

Protocol frozen at commit 761938d122. Arm commit e5aa2497f9. Date 2026-12-15.

## Verdict per task tag

Each scored task carries one tag, registered in `splits.json` before the scored runs:

- `procedure`: The toolkit restates a codifiable best practice the base model can already follow. Tasks with this tag: babysit-pr (5), plan-feature (5).
- `judgment`: The toolkit supplies when, why, or which: a selection or a decision in context. Tasks with this tag: respond-review-comments (5), review-pr (5), triage-pr-comments (5).

Two raters tagged every task. They gave the same tag to 22 tasks out of 25. Each difference has a written resolution in `splits.json`.

Reading rule: a toolkit win on `procedure` tasks is weak evidence for the release, because the base model absorbs that value. A win on `judgment` tasks is the release-grade evidence. The release gate line below comes from the `judgment` split.

### toolkit against base, by task tag

| Task tag | claude | codex |
|---|---|---|
| judgment | toolkit ties (ratio 1.296) | toolkit loses (ratio 2.134) |
| procedure | toolkit ties (ratio 1.356) | toolkit loses (ratio 3.273) |

### lean against base, by task tag

| Task tag | claude |
|---|---|
| judgment | lean ties (ratio 1.101) |
| procedure | lean ties (ratio 1.121) |

Release gate: not met. The toolkit arm wins on neither `judgment` nor `procedure` tasks. It loses on `judgment` tasks on codex. The `judgment` tracks of the toolkit arm on claude: respond-review-comments ties, review-pr ties, triage-pr-comments ties. The `judgment` tracks of the toolkit arm on codex: respond-review-comments loses, review-pr loses, triage-pr-comments loses. The `judgment` tracks of the lean arm on claude: respond-review-comments ties, review-pr ties, triage-pr-comments ties. Under the second rater's tags the `judgment` reading is claude ties; codex loses.

### claude: cost per accepted outcome, by task tag

| Task tag | Arm | Runs | Accepted | Tokens / accepted = tokens per accepted outcome | Ratio to base | Reading | CLI dollars per accepted outcome | Dollar ratio to base | Runs with a skill start | Rework items | Seconds | Runs with no usage record |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| judgment | base | 150 | 148 | 19,258,300 / 148 = 130,124 | 1.000 | baseline | $10.28 / 148 = $0.069 | 1.000 | 0 of 150 | 2 | 3,063 | 0 |
| judgment | toolkit | 150 | 150 | 25,304,388 / 150 = 168,696 | 1.296 | ties | $13.46 / 150 = $0.090 | 1.292 | 0 of 150 | 0 | 3,305 | 0 |
| judgment | lean | 150 | 150 | 21,494,361 / 150 = 143,296 | 1.101 | ties | $11.48 / 150 = $0.077 | 1.102 | 0 of 150 | 0 | 3,215 | 0 |
| judgment | aa | 150 | 149 | 19,299,864 / 149 = 129,529 | 0.995 | ties | $10.23 / 149 = $0.069 | 0.989 | 0 of 150 | 1 | 3,087 | 0 |
| procedure | base | 100 | 87 | 13,887,747 / 87 = 159,629 | 1.000 | baseline | $7.90 / 87 = $0.091 | 1.000 | 0 of 100 | 13 | 4,029 | 0 |
| procedure | toolkit | 100 | 89 | 19,271,272 / 89 = 216,531 | 1.356 | ties | $10.47 / 89 = $0.118 | 1.295 | 1 of 100 | 11 | 4,358 | 0 |
| procedure | lean | 100 | 87 | 15,563,753 / 87 = 178,894 | 1.121 | ties | $8.82 / 87 = $0.101 | 1.117 | 0 of 100 | 13 | 4,310 | 0 |
| procedure | aa | 100 | 90 | 13,790,243 / 90 = 153,225 | 0.960 | ties | $7.88 / 90 = $0.088 | 0.964 | 0 of 100 | 10 | 4,228 | 0 |

### claude: A/A by task tag (not the registered control): holds

The registered A/A control is per track. This table applies the same rule and band to the pooled runs of each tag. It is for information: a reading outside the band here does not void the scored runs, and the band was not sized for these larger cells.

| Task tag | base | A/A | A/A over base | Reading (band 0.6, 1.667) |
|---|---|---|---|---|
| judgment | 19,258,300 / 148 = 130,124 | 19,299,864 / 149 = 129,529 | 0.995 | inside |
| procedure | 13,887,747 / 87 = 159,629 | 13,790,243 / 90 = 153,225 | 0.960 | inside |

### codex: cost per accepted outcome, by task tag

| Task tag | Arm | Runs | Accepted | Tokens / accepted = tokens per accepted outcome | Ratio to base | Reading | CLI dollars per accepted outcome | Dollar ratio to base | Runs with a skill start | Rework items | Seconds | Runs with no usage record |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| judgment | base | 150 | 150 | 16,546,061 / 150 = 110,307 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 150 | 0 | 6,074 | 0 |
| judgment | toolkit | 150 | 150 | 35,301,951 / 150 = 235,346 | 2.134 | loses | NOT MEASURED | n/a | 136 of 150 | 0 | 7,551 | 0 |
| judgment | aa | 150 | 150 | 16,583,930 / 150 = 110,560 | 1.002 | ties | NOT MEASURED | n/a | 0 of 150 | 0 | 6,120 | 0 |
| procedure | base | 100 | 77 | 10,674,741 / 77 = 138,633 | 1.000 | baseline | NOT MEASURED | n/a | 0 of 100 | 23 | 4,113 | 0 |
| procedure | toolkit | 100 | 80 | 36,296,635 / 80 = 453,708 | 3.273 | loses | NOT MEASURED | n/a | 96 of 100 | 20 | 7,007 | 0 |
| procedure | aa | 100 | 77 | 10,784,511 / 77 = 140,059 | 1.010 | ties | NOT MEASURED | n/a | 0 of 100 | 23 | 4,148 | 0 |

### codex: A/A by task tag (not the registered control): holds

The registered A/A control is per track. This table applies the same rule and band to the pooled runs of each tag. It is for information: a reading outside the band here does not void the scored runs, and the band was not sized for these larger cells.

| Task tag | base | A/A | A/A over base | Reading (band 0.6, 1.667) |
|---|---|---|---|---|
| judgment | 16,546,061 / 150 = 110,307 | 16,583,930 / 150 = 110,560 | 1.002 | inside |
| procedure | 10,674,741 / 77 = 138,633 | 10,784,511 / 77 = 140,059 | 1.010 | inside |

## Corrections by type, per arm

Human correction minutes are `NOT MEASURED`: no human reads an unattended run. The registered proxy counts the corrections that a human owes after each scored run, by type, from the frozen mapping in `splits.json`. An accepted run is one `approval-only`. Each failed check and each rubric item that the judge failed is one `procedure-fix` or one `technical-or-system-decision`. A run that is void, or that is not accepted with no failed item on record, is one `unclassified`. A rubric item with no judge result adds no correction here. So these counts can be lower than the rework items of the track tables, which count such an item as failed.

Reading rule: an arm that lowers corrections by turning the human into an approver is not a win. An arm that removes `procedure-fix` corrections and leaves the `technical-or-system-decision` corrections with the human is the win.

| Harness | Arm | Runs | approval-only (runs) | procedure-fix (failed items) | technical-or-system-decision (failed items) | unclassified (runs) | Correction minutes |
|---|---|---|---|---|---|---|---|
| claude | aa | 250 | 239 | 0 | 11 | 0 | NOT MEASURED |
| claude | base | 250 | 235 | 0 | 15 | 0 | NOT MEASURED |
| claude | lean | 250 | 237 | 1 | 12 | 0 | NOT MEASURED |
| claude | toolkit | 250 | 239 | 0 | 11 | 0 | NOT MEASURED |
| codex | aa | 250 | 227 | 3 | 20 | 0 | NOT MEASURED |
| codex | base | 250 | 227 | 3 | 20 | 0 | NOT MEASURED |
| codex | toolkit | 250 | 230 | 0 | 20 | 0 | NOT MEASURED |
