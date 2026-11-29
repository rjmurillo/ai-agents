# Review feedback, 90 days

Which review comments on this repository's pull requests ended in a change,
and which of those changes could a skill, a reference file, or a gate make
unnecessary? This directory holds the protocol, the findings that passed
admission, the opportunities read from them, and the measured effect of each
proposed change.

It extends `evals/third-party-review-gap/` and does not rebuild it. That
corpus covers bot threads on pull requests #6110 to #7380 and stays frozen.

## Protocol

Written on 2026-11-29, after the counts below and before any thread text was
read. The first commit of this directory holds only this section.

### Data

Read on 2026-11-29 from `rjmurillo/ai-agents` with
`scripts/eval/mine_third_party_review_findings.py --limit 1760`: 227 GraphQL
requests, 931 points. The dump is not committed; it holds comment text.

| Fact | Count on 2026-11-29 |
|---|---|
| Pull requests read (#5402 to #7913) | 1760 |
| Review threads | 5266 |
| Threads a third-party bot opened | 4283 |
| Threads the pull request author's login opened | 983 |
| Threads with an accepting author reply that cites a fix commit | 3421 |

The window is pull requests created on or after 2026-08-31, which starts at
#5433. Rows from #5402 to #5432 are dropped.

The agent account and the maintainer share one login, so a thread that login
opened is counted as `self`, never as human. Git identity cannot prove a human
acted.

### Admission

One rule for every opener. A thread is a finding only when the author's first
reply cites a fix commit, that commit resolves locally, it touches the thread's
path, and it descends from the commit under review. These are the steps of
`_third_party_gap_build.admit`, applied to bot threads and to `self` threads
alike.

### Split

| Split | Pull requests | Use |
|---|---|---|
| `derive` | #5433 to #7380 | Read rows, name opportunities, write changes |
| `heldout` | #7381 to #7913 | Measure only |

The cut is the end of the earlier corpus. No held-out row was mined before
2026-11-29. Held-out rows are labeled with the same brief as derive rows, by a
model that sees no proposal.

### What counts as an opportunity

All three must hold:

1. The same lesson recurs on 3 or more derive pull requests.
2. The gap is open at this branch's fork point: no gate, rule, or skill text
   there already states the lesson or checks it.
3. A deterministic grader can score it. A model judge is advisory only
   (ADR-058).

### Keep rule

At most 3 changes ship. Each one is measured on the held-out split and kept
only when it passes its rule:

- **Static check.** The check, run on the file at the commit under review,
  flags a line within 3 of the thread's line for at least half of the
  held-out findings of its class, where the checks at the fork point flag
  none. Of 20 flags sampled from lines that held-out pull requests added, at
  most 2 are false.
- **Skill, rule, or reference text.** With graders frozen before any scored
  run, the treatment arm passes more held-out cases than the baseline arm, and
  the exact two-sided McNemar test on the discordant cases gives p below 0.05.

A change that fails its rule leaves this pull request and stays here as a
recorded null result.

### Amendment 1 (2026-11-29): small held-out classes

Written after the derive patterns were counted and before any held-out
pattern count was computed or read. The pattern labels for held-out rows
existed on disk; only their enum validity was checked.

"At least half" is not a test when a class has few held-out rows: 2 of 4 and
0 of 4 are both inside one another's 95% interval. So:

- A static check whose class has 10 or more held-out rows is judged by the
  keep rule above, unchanged.
- A static check whose class has fewer than 10 held-out rows is reported as
  `underpowered`. Its held-out counts are printed and decide nothing alone.
  It is kept only when all three hold: it flags at least half of the derive
  rows of its class where the fork-point checks flag none, the false-flag
  sample passes (at most 2 of 20), and it flags at least 1 held-out row when
  the class has any. The derive figure is in-sample, because the check was
  written from those rows, and every table that prints it says so.
- Class membership for scoring is the frozen `pattern` label, narrowed only
  by a mechanical filter stated with the result (for example: the thread
  path is a Python file). No row is dropped from a class after its replay
  result is known.
