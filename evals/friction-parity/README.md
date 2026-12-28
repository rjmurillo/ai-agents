# friction-parity

Measures whether the friction filing gate and the factory loop read one issue body the
same way. The gate is the friction skill: body cases call its validator through
`filing_gate.check_body`, and the filing cases run its `file_issue.py`. The factory side is `build_queue` in `scripts/factory/loop_queue.py`. Issue
8231 names the five cases that split them.

## What it counts

The score is the number of mismatches. Lower is better, 0 is the goal.

- Body cases: the gate passes a body exactly when the factory reads the counts and the
  cost that the body states.
- `label_failure`: GitHub refuses one label while the gate files an issue. When the issue
  is in the factory queue, `read_state.py` and the queue agree on `unmeasured`.
- `published_text`: the text the gate checked is the text `new_issue.py` publishes. The
  runner builds that text with the argument checks of `new_issue.py` itself.

`known_open` cases run and print, and never count.

The score measures agreement, so a parser that reads nothing would also score 0.
`tests/factory/test_friction_parity.py` pins which bodies the gate passes.

## Cases

`cases.json` was frozen on 2026-12-24, before the fix, and measured on commit 408fc3c7ef.
Groups: `control`, `fixed-8211` (the two cases PR 8211 fixed), `issue-case-1` to
`issue-case-5`, and three groups found when both parsers were read side by side:
`tokenizer` (code fences), `range` (the factory's maximum values), and `override` (a
`friction-finding` block that replaces the schema v1 sections).

`unit` was the known open case until 2026-12-28: the gate accepted any unit word, such as
`dollars`. The factory maps only the units in `judge_format.cost_units` of the blueprint.
The blueprint does not ship with the skill, so `COST_UNITS` in `friction_schema.py` lists the
same names, and `tests/factory/test_friction_parity.py` holds the two equal.

## Results

- Before: 15 of 22 mismatches (commit 408fc3c7ef, 2026-12-24).
- After: 0 of 22 mismatches (2026-12-24, the change for issue 8231).
- With the `unit` case scored: 0 of 23 mismatches (2026-12-28).

## Run

```bash
uv run python scripts/eval/eval_friction_parity.py
```

Exit code 0 is no mismatch, 1 at least one, 2 an unreadable cases file.
