# Workflow value: toolkit against base on daily non-bug-fix tasks: replication of two runs

- run 1: freeze commit 110cf2e144, 1,764 rows, run of record. (at 110cf2e144, 2026-12-15)
- run 2 (placeholder): freeze commit 110cf2e144, 1,764 rows, prior run. (at 110cf2e144, 2026-12-15)

## Replication by track

### toolkit against base

| Harness | Track | Ratio, run 1 | Verdict, run 1 | Ratio, run 2 (placeholder) | Verdict, run 2 (placeholder) | Verdict changed |
|---|---|---|---|---|---|---|
| claude | babysit-pr | 1.322 | ties | 1.322 | ties | no |
| claude | plan-feature | 1.298 | ties | 1.298 | ties | no |
| claude | respond-review-comments | 1.309 | ties | 1.309 | ties | no |
| claude | review-pr | 1.292 | ties | 1.292 | ties | no |
| claude | triage-pr-comments | 1.289 | ties | 1.289 | ties | no |
| codex | babysit-pr | 2.453 | loses | 2.453 | loses | no |
| codex | plan-feature | 5.113 | loses | 5.113 | loses | no |
| codex | respond-review-comments | 1.901 | loses | 1.901 | loses | no |
| codex | review-pr | 2.912 | loses | 2.912 | loses | no |
| codex | triage-pr-comments | 1.901 | loses | 1.901 | loses | no |

### lean against base

| Harness | Track | Ratio, run 1 | Verdict, run 1 | Ratio, run 2 (placeholder) | Verdict, run 2 (placeholder) | Verdict changed |
|---|---|---|---|---|---|---|
| claude | babysit-pr | 1.097 | ties | 1.097 | ties | no |
| claude | plan-feature | 1.100 | ties | 1.100 | ties | no |
| claude | respond-review-comments | 1.101 | ties | 1.101 | ties | no |
| claude | review-pr | 1.101 | ties | 1.101 | ties | no |
| claude | triage-pr-comments | 1.064 | ties | 1.064 | ties | no |

## Replication by task tag

### toolkit against base

| Harness | Task tag | Ratio, run 1 | Verdict, run 1 | Ratio, run 2 (placeholder) | Verdict, run 2 (placeholder) | Verdict changed |
|---|---|---|---|---|---|---|
| claude | judgment | 1.299 | ties | 1.299 | ties | no |
| claude | procedure | 1.311 | ties | 1.311 | ties | no |
| codex | judgment | 2.162 | loses | 2.162 | loses | no |
| codex | procedure | 3.439 | loses | 3.439 | loses | no |

### lean against base

| Harness | Task tag | Ratio, run 1 | Verdict, run 1 | Ratio, run 2 (placeholder) | Verdict, run 2 (placeholder) | Verdict changed |
|---|---|---|---|---|---|---|
| claude | judgment | 1.093 | ties | 1.093 | ties | no |
| claude | procedure | 1.094 | ties | 1.094 | ties | no |

## A/A control

| Harness | Run | Control | Lowest A/A ratio | Highest A/A ratio |
|---|---|---|---|---|
| claude | run 1 | holds | 0.966 | 0.983 |
| claude | run 2 (placeholder) | holds | 0.966 | 0.983 |
| codex | run 1 | holds | 0.986 | 1.118 |
| codex | run 2 (placeholder) | holds | 0.986 | 1.118 |

## Accepted outcomes

| Harness | Arm | Accepted of scored, run 1 | Accepted of scored, run 2 (placeholder) |
|---|---|---|---|
| claude | aa | 234 of 250 | 234 of 250 |
| claude | base | 233 of 250 | 233 of 250 |
| claude | lean | 238 of 250 | 238 of 250 |
| claude | toolkit | 235 of 250 | 235 of 250 |
| codex | aa | 227 of 250 | 227 of 250 |
| codex | base | 229 of 250 | 229 of 250 |
| codex | toolkit | 227 of 250 | 227 of 250 |

## Spend

| Run | Harness | Attempts | Tokens | Dollars |
|---|---|---|---|---|
| run 1 | claude | 1,009 | 147,531,146 | $80.88 |
| run 1 | codex | 755 | 125,288,403 | not given by the CLI |
| run 2 (placeholder) | claude | 1,009 | 147,531,146 | $80.88 |
| run 2 (placeholder) | codex | 755 | 125,288,403 | not given by the CLI |

Total, run 1: 1,764 attempts, 272,819,549 tokens, $80.88. (at 110cf2e144, 2026-12-15)
Total, run 2 (placeholder): 1,764 attempts, 272,819,549 tokens, $80.88. (at 110cf2e144, 2026-12-15)

Tokens of run 2 (placeholder) over tokens of run 1: 1.00. (at 110cf2e144, 2026-12-15)

## Verdict changes

0 of 15 verdicts changed. (at 110cf2e144, 2026-12-15)

## Reports

- [run 1](run-1/report.md)
