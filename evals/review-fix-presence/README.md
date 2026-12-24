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

The run on 2026-12-23 took about 50 seconds.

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
| 5 | Rule 4 with other thresholds, or runs of four tokens | 2 to 7 | at most 0.842 |
| 6 | Rule 4 with a minimum change size, or with merge commits judged | 1 to 3 | at most 0.842 |

Iterations 5 and 6 brought no gain, so the work stopped at rule 4.

Two later changes came from review, not from the score, and left it at 0.842 (2026-12-23):

- A file that is back to its exact text from before the fix is `absent`, unless one other
  file gained every line the fix added. Before that, a reverted reorder, repeat, or
  indentation kept its tokens and read as `present`.
- A move needs at least two matching triples. On this corpus, three or more lowered F1.

## Labels and limits

- Model labelers read the diffs without the checker's verdicts. No person labeled a case.
- The rule was set on the tuning cases. The validation cases were drawn and labeled
  after the rule was set, and they were not used to choose it.
- Both sets were sampled toward hard cases, such as fixes with no surviving line. The
  precision here is not the rate in daily use. On all 1,696 comparable references from
  the 312 pull requests, the rule flagged 20 (2026-12-23).
- Two tuning labels changed from `absent` to `present`, marked `relabeled`. Their
  text stands in another file at the head, and `why` names the line.
- The two false alarms in the validation set (RF220, RF233) are fixes reworded almost
  completely, one of them in another file. Token runs cannot tell that from a revert.
- The one miss there (RF200) dropped the fix's wording, but another changed file shares
  enough of its text to look like a move.
- A fix that only moved, repeated, or indented lines is `unknown` once its file gets any
  other edit after the revert. The status stays `reachable`, and `fix_unknown_count` counts it.
