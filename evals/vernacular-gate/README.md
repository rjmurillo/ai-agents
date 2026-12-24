# Vernacular gate

This eval scores the CI gate that scans pull request diffs for AI vernacular and
banned words (issue #8342). It calls no model and no network.

Each case in `corpus.json` is an excerpt of one Markdown file at one merged commit,
with the lines that commit changed. `expect` lists the tells an author should fix.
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

`prose_lint.py` found the candidates, so the corpus holds no tell that script cannot
see. Recall here means "the gate keeps what the engine finds". It does not measure
tells that the engine misses.

## Score

| Gate | Set | Tells | Misses | False alarms | F1 |
|---|---|---|---|---|---|
| None, base `73fb79823f` (2026-12-24) | dev | 74 | 74 | 0 | 0.000 |
| None, base `73fb79823f` (2026-12-24) | heldout | 99 | 99 | 0 | 0.000 |
| None, base `73fb79823f` (2026-12-24) | all | 173 | 173 | 0 | 0.000 |
