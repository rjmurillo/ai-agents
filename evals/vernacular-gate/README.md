# Vernacular gate

This eval scores the CI gate that scans pull request diffs for AI vernacular and
banned words (issue #8342). It calls no model and no network.

Each line of `fixtures/corpus.jsonl` is one case: an excerpt of one Markdown file at one merged
commit, with the lines that commit changed. `expect` lists the tells an author should fix.
`literal` lists matches the gate should stay quiet on, each with the reason:

| Reason | Meaning |
|---|---|
| `literal-underscore` | The word names the `_` character |
| `quoted` | The text quotes the word or phrase, or lists it as an example |
| `word-list` | A table or list of the banned words |
| `term-of-art` | A fixed term, such as an architecturally significant requirement |
| `statistical` | Statistical significance or significant figures |
| `slug` | A generated keyword line that repeats a file name |
| `conditional` | "when X is not Y, it is Z", which is a condition and not a contrast |
| `unchanged-line` | The commit did not change the line |

## Run it

```bash
uv run python scripts/eval/eval_vernacular_gate.py                  # this checkout
uv run python scripts/eval/eval_vernacular_gate.py --root <checkout> # another checkout
uv run python scripts/eval/eval_vernacular_gate.py --show dev       # wrong answers
```

A checkout with no gate reports nothing, so it scores each tell as a miss.
`--root` imports the gate of that checkout, so name only a checkout you trust.

## Corpus

Collected 2026-12-24 from the 2,700 merged commits before `73fb79823f` (2026-12-24).
A hash of the path and line put each case in `dev` or `heldout`. Tune on `dev` only.
One in six em dash findings is kept, because two old handoff files held most of them.

An agent wrote the labels before the gate existed. No second reader checked them.

Each excerpt is a copy, except `b027`. That case names a retired tool in other words,
because `tests/test_forgetful_decommission_scope.py` refuses the name in live files.

`prose_lint.py` found the candidates, so the corpus holds no tell that script cannot
see. Recall here means "the gate keeps what the engine finds". It does not measure
tells that the engine misses.

## Score

| Gate | Set | Tells | Misses | False alarms | F1 |
|---|---|---|---|---|---|
| None, base `73fb79823f` (2026-12-24) | dev | 74 | 74 | 0 | 0.000 |
| None, base `73fb79823f` (2026-12-24) | heldout | 99 | 99 | 0 | 0.000 |
| None, base `73fb79823f` (2026-12-24) | all | 173 | 173 | 0 | 0.000 |
| This change (2026-12-24) | dev | 74 | 1 | 4 | 0.967 |
| This change (2026-12-24) | heldout | 99 | 0 | 2 | 0.990 |
| This change (2026-12-24) | all | 173 | 1 | 6 | 0.980 |

`tests/eval/test_eval_vernacular_gate.py` fails when either split drops below its score.

## Iterations

Each row adds one rule to the row above it and scores the `dev` split (2026-12-24).
`heldout` was first scored after the last row.

| # | Rule | Misses | False alarms | F1 |
|---|---|---|---|---|
| 1 | Report what `prose_lint.py` finds on a changed line | 0 | 38 | 0.796 |
| 2 | Drop a word in a list of banned or single words | 0 | 25 | 0.855 |
| 3 | Drop `underscore` when it names the character | 0 | 16 | 0.902 |
| 4 | Drop a word or phrase in double quotes | 1 | 10 | 0.930 |
| 5 | Drop a slug of four or more parts | 1 | 9 | 0.936 |
| 6 | Drop a fixed term from architecture or statistics | 1 | 7 | 0.948 |
| 7 | Drop a capitalized compound name (kept) | 1 | 4 | 0.967 |
| 8 | Drop "when X is not Y, it is Z" | 1 | 4 | 0.967 |
| 9 | Follow a quote that opens on an earlier line | 1 | 4 | 0.967 |

Rows 8 and 9 brought no gain, so the work stopped at row 7 and neither rule is in the
gate. Review then narrowed rules 2, 3, and 4, because dense prose such as "robust, crucial,
and pivotal" passed. The `dev` score did not change. `heldout` was scored a second time after
that change, also with no difference, and no rule came from it. A first version of row 8 read the whole sentence and scored 0.897 on a shorter rule set.

## Replay

The gate ran on the 700 merges before `73fb79823f` (2026-12-24). It read 83,880 changed
lines in 3,712 files and would have failed 2 merges. Both hits are literal uses: a quoted
"significant", and a keyword line in a memory index. So on recent merges the gate is
quiet, and its value is the older kind of change that `fixtures/corpus.jsonl` holds.

To repeat it, run `vernacular_gate.py --base-ref <merge>^ --head-ref <merge>` for each merge
that `git log --first-parent -n 700 --format=%H 73fb79823f` lists, and add up the summaries.
