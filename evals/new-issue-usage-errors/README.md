# new-issue-usage-errors

Counts the failed `new_issue.py` runs a caller pays before every usage error is fixed.
Issue 7814 measured three runs for one command line with three errors.

## What it counts

The runner plays a caller that knows only what the script prints. It runs
`new_issue.py --dry-run`, applies the fix for each defect the error message names, and runs
again until exit 0. The score is the number of runs that exit 2. Lower is better.

The floor is one failed run for a case with a defect, and zero for a case without one. Each
run is a real subprocess, and no run calls GitHub.

## Cases

`cases.json` was frozen on 2026-12-25, before the fix. Groups:

- `control`: no defect, or one. These must stay at the floor.
- `issue-7814`: the measured case, a group-writable body file and both Step 0 flags missing.
- `flags`: two problems in `--blocked-by` and `--signal`.
- `cross-input`: problems in different inputs, such as the title, the milestone, a label, and
  the body file.
- `body-step0`: two problems in a `## Step 0` block that the body carries.
- `one-answer`: two problems in the text of one answer.

Two kinds of error are outside the cases. `argparse` reports its own errors, such as a
missing `--source`, before the script checks anything. The checks on one body file run in
order, because a file that does not exist has no mode.

## Results

- Before: 31 failed runs, floor 14 (commit 76500ebbd6, 2026-12-25).
- After: 14 failed runs, floor 14 (2026-12-25, the change for issue 7814).

## Run

```bash
uv run python scripts/eval/eval_new_issue_usage_errors.py
```

Exit code 0 is every case at its floor, 1 at least one above it, 2 a broken cases file.
