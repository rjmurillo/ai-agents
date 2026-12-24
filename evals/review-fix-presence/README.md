# Review fix presence

This eval scores how well `check_review_thread_resolution_shas.py` finds a resolved
review thread whose cited fix no longer stands at the pull request head (issue #7897).

Each case is one resolved thread from this repository: the thread path, the cited
commit, the head, and a label. `present` means the change still stands, also when it
was reworded or moved to another file. `absent` means it does not. The runner feeds
each case to `build_report` and counts any status other than `reachable` as flagged.
It calls no model and no GitHub API. It fetches missing heads from `refs/pull/<n>/head`.

## Run it

```bash
uv run python scripts/eval/eval_review_fix_presence.py               # working tree
uv run python scripts/eval/eval_review_fix_presence.py --ref <commit> # checker at a commit
```

`--ref` imports and runs the checker of that commit, so name only a commit you trust.
The run on 2026-12-23 took about 15 seconds with every head in the clone.

## Score

Corpus collected 2026-12-23 from 312 pull requests, #7414 to #8393. It holds 162 cases.

| Checker | Set | Absent | Hits | False alarms | Misses | F1 |
|---|---|---|---|---|---|---|
| Base `ae0544be06` (2026-12-23) | all | 19 | 0 | 0 | 19 | 0.000 |
| This change (2026-12-23) | tuning (122) | 10 | 8 | 1 | 2 | 0.842 |
| This change (2026-12-23) | validation (40) | 9 | 8 | 2 | 1 | 0.842 |
| This change (2026-12-23) | all | 19 | 16 | 3 | 3 | 0.842 |

## Iterations

All rows score the same 162 cases (2026-12-23). F1 is for all cases.

| # | Rule for `absent` | False alarms | F1 |
|---|---|---|---|
| 1 | No whole added line is in the file at the head | 84 | 0.298 |
| 2 | At most 15% of the new token pairs are in the file | 43 | 0.430 |
| 3 | Rule 2, and no other file gained 25% of the new pairs | 7 | 0.762 |
| 4 | Rule 2, and no other file gained 8% of the new token triples (kept) | 3 | 0.842 |
| 5 | Rule 4 with other thresholds, or runs of four tokens, before the two-triple minimum below | 2 to 7 | at most 0.842 |
| 6 | Rule 4 with a minimum change size, or with merge commits judged | 1 to 3 | at most 0.842 |

Iterations 5 and 6 brought no gain, so the work stopped at rule 4.

Later changes came from review, not from the score, and left it at 0.842 (2026-12-23):

- A file that is back to its exact text from before the fix is `absent`, unless one other
  file gained every line the fix added. Before that, a reverted reorder, repeat, or
  indentation kept its tokens and read as `present`.
- A share of the triples counts as a move from two matching triples on. On this corpus, three or more lowered F1.
  With this rule, a share of 5% or 6% of the triples would give 0.865 instead of 0.842
  (2026-12-24). The gain is one validation case, so the share stays at 8%.
- When the fix's own file is gone or empty, one other file that gained every line it added
  also counts as a move (2026-12-24). Before that, a fix of a few words read as `absent`
  after a rename. While the file still has text, this counts only after an exact revert
  (the first rule in this list). There, a common line such as `return None` that another
  file gained can still hide the revert.
- If a fix only moved or indented lines and its file is gone or empty, the text of the
  whole file is compared instead.
- The thread's own file cannot count as the file a fix moved to.
- Lines are counted, so one more or one fewer copy of a line is a change. A fix that only
  repeats a line is `unknown` until the file is deleted, emptied, or back to its text from
  before the fix.
- A fix that only removed lines is `absent` when at least half of the four-token runs it
  removed are back. Counting single lines called two standing removals `absent`. The
  rule was also run on 915 edits that only removed lines, from the last 2,500 commits up
  to `6e3e03c845` (run on 2026-12-24). It flags 1 and leaves 30 `unknown`. The 1 removed
  five copies of a line, and one copy is back.

## Labels and limits

- Model labelers read the diffs without the checker's verdicts. No person labeled a case.
  5 of the 19 `absent` labels have low confidence (corpus of 2026-12-23).
- The first rule was set on the tuning cases, before the validation cases were drawn. The
  variants in rows 5 and 6 were compared on all 162 cases (2026-12-23), so validation is
  not an untouched test set.
- The sets are not independent. 29 of the 40 validation cases, and 7 of its 9 `absent`
  cases, come from a pull request that is also in tuning (2026-12-23).
- Two pull requests, #8113 and #7505, supply 13 of the 19 `absent` cases (2026-12-23).
- Two tuning labels changed from `absent` to `present`, marked `relabeled`. Their text
  stands in another file at the head, and `why` names the line. With the first labels,
  F1 is 0.800 for all cases and 0.762 for tuning (2026-12-23).
- No `absent` case is a fix that only removed lines. The share of removed runs that must
  return (50%) is a judgment, not a measured threshold.
- The counts of the 312 pull requests and of the 915 edits, and the iteration rows other
  than rule 4, come from one-time scripts and edits that are not in the repository. The
  runner here reproduces only the scores of the base and of this change.
- Both sets were sampled toward hard cases, such as fixes with no surviving line. The
  precision here is not the rate in daily use. The 312 pull requests hold 1,696 references
  to a commit in the head (2026-12-23). The rule compared 1,208, flagged 20, and answered
  `unknown` for 488.
- The two false alarms in the validation set (RF220, RF233) are fixes reworded almost
  completely, one of them in another file. Token runs cannot tell that from a revert.
- The one miss there (RF200) dropped the fix's wording, but another changed file shares
  enough of its text to look like a move.
- A fix that only moved, repeated, or indented lines is `unknown` once its file gets any
  other edit after the revert. If the file is deleted or emptied, the fix is `absent`. An `unknown`
  keeps the status `reachable`, and `fix_unknown_count` counts it.
