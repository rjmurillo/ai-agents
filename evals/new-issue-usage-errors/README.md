# new-issue-usage-errors

Counts the failed `new_issue.py` runs a caller pays before every usage error is fixed.
Issue 7814 measured three runs for one command line with three errors.

## What it counts

The runner plays a caller that knows only what the script prints. It runs
`new_issue.py --dry-run`, applies the fix for each defect the error message names, and runs
again until exit 0. The score is the number of runs that exit 2. Lower is better.

The floor is one failed run for a case with a defect, and zero for a case without one. No
run calls GitHub.

An error that names no open defect breaks the case, so a false error cannot score as a clean
run. The one exception is an error that starts with "If", which states a condition the
caller can check, such as a body without a Step 0 block.

## Cases

`cases.json` was frozen on 2026-12-25, before the fix. Groups:

- `control`: no defect, or one. These must stay at the floor.
- `issue-7814`: the measured case, a group-writable body file and both Step 0 flags missing.
- `flags`: two problems in `--blocked-by` and `--signal`.
- `cross-input`: problems in different inputs, such as the title, the milestone, a label, and
  the body file.
- `body-step0`: two problems in a `## Step 0` block that the body carries.
- `one-answer`: two problems in the text of one answer.

The script cannot know three kinds of error yet, so they are outside the cases:

- `argparse` reports its own errors, such as a missing `--source`, before the script checks
  anything.
- The checks on one body file run in order. A file that does not exist has no mode.
- Errors inside a body that the script could not read, or that has no line breaks, show up
  after that body is fixed.

Unit tests, not cases, cover an invalid `--owner` or `--repo` and a secret in a Step 0 block.
A secret hidden in a comment shows up only after the secrets in the answers are gone.

## Results

- Before: 31 failed runs, floor 14 (commit 76500ebbd6, 2026-12-25).
- After: 14 failed runs, floor 14 (2026-12-25, the change for issue 7814).
- Steps: 31, then 18 (errors in separate inputs together), then 14 (errors in one Step 0
  block and in one answer together).

## Run

```bash
uv run python scripts/eval/eval_new_issue_usage_errors.py
```

Exit code 0 is every case at its floor, 1 at least one above it, 2 a broken cases file.
