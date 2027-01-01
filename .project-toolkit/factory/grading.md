# Grading with the base tests

A worker must not edit the tests that grade its own work. The grader enforces
this rule on every pull request, in the factory and outside it. The code is in
[`scripts/grading/`](../../scripts/grading/__main__.py).

## What the grader does

The job `Grade with the base tests (blocking)` in
[`pytest.yml`](../../.github/workflows/pytest.yml) runs on each pull request. It
fails when someone starts the workflow by hand on a branch other than `main`,
because that run has no pull request to grade.
`Run Python Tests` is a required check, and it needs this job to succeed.

1. It takes the grader from `main`, not from the head.
2. It takes the merge of the head into the base, and checks out the base and the
   merge in clones of its own.
3. It puts the base text back in each existing test, test helper, pytest
   setting, and frozen eval asset that the pull request touched. New files in
   test folders, new entries in the root, and new files that can steer pytest
   stay out.
   A test counts when it is in `tests/` or `packages/<name>/tests/`.
4. It runs those tests on the base and on the merge.
5. It writes the run record. `restored` names each file that it put back. The
   job uploads the record as the artifact `grade-record-<attempt>`. Without a
   run, `restored` is empty.

A base test that passes on the base must pass on the merge. A test that fails
runs one more time, and one pass is enough. If it fails both times, the touched
file needs a ruling. These also need one, whatever the tests say:

- A file that no run can grade, such as a frozen eval asset, a `conftest.py`, or
  a test file whose run stops early.
- A test that is red or skipped on the base, when code that can act on it
  changes in its own file or in a touched helper.
- A new entry in the root, because the grade runs without it.
- A new file in the folder of an eval that exists, such as `evals/<name>/cases/`.
  A new result does not, and neither does a new skill or agent case in a folder
  of its own.

Every file that exists under `evals/` is a frozen asset, except guides, run
ledgers, and Python code. In a folder of eval inputs, such as
`evals/<name>/cases/` or `evals/<name>/graders/`, those are frozen too.

## What a worker does

- Before the pull request opens, commit and run
  `uv run python -m scripts.grading`. Add `--pull-request <n>` when the pull
  request exists. Grade again after each push that touches a test, a pytest
  setting, or an eval asset. A red grade is a reason to repair the code, not the test.
- When the task needs a different test, open the pull request with the red grade.
  Post the dispute comment that the grader prints there. Give the reason for each
  edit. Then ask the factory judge for the ruling under the
  [factory protocol](protocol.md#lights-out-escalation).
- An issue gets at most two disputes without an acceptance. The grader counts them on one
  pull request. For a new pull request for the same issue, the worker adds the
  disputes of the old one and names the total in the new dispute.
- After the second one, wait until both have a ruling. If both are rejected,
  stop. Post the restored files and the dispute links on the issue, close the pull request
  unmerged, and report the abandon with the step `grade`. The [exception](protocol.md#exception-state) then goes to June.
- Take the after number of an eval with the graders, fixtures, and baselines of
  the launch base. A change to one of them is its own pull request.

## Who rules

The [factory judge](judge.md) writes the ruling comment with the reviewer
`factory-judge`. June is the fallback, and rules when a dispute is about the judge
or the grader. The worker and its subagents do not rule. The reviewer reads the diff of each disputed file and
accepts only an edit that the task needs. A label, a merge approval, or a
settled thread is not a ruling. A new edit of the file voids the ruling.

After the ruling, run the failed job again. The grader reads the comments on
each run.

## Before a merge

The merge gate needs a green `Run Python Tests` on the exact head. The job file
comes from the head, so the head can turn this gate off. For a pull request that
touches one of these, do both steps below:

- `.github/workflows/pytest.yml` or `.github/actions/`.
- `scripts/ci/require_job_results.py`, `scripts/grading/`, or a module that the grader
  loads. Examples: a file in `scripts/recheck/` or `scripts/oneshot_cases/`.
- A script that chooses which tests CI runs or builds the pytest command, or a module
  that such a script loads. Examples: `scripts/ci/run_pytest_partition.py`,
  `scripts/ci/run_pytest_non_tmp.py`, `scripts/ci/pytest_module_split.py`,
  `scripts/ci/split_durations_map.py`, `scripts/ci/consecutive_breach.py`,
  `scripts/ci/run_mutation_harnesses.py`, and
  `scripts/validation/check_zero_collection_tests.py`.
- A pytest plugin outside `tests/`, or a module that a `conftest.py` or such a plugin
  loads. Example: a file in `scripts/testing/`. It can hide a test from every run, and
  the grader does not put it back.
- Another workflow, when the change gives it a job with the name `Run Python Tests`.

1. A reviewer that did not write the change checks the diff. It must keep the
   job, its steps, and its place in `test-result`. It must not weaken the grader
   or add a second `Run Python Tests`. It must not hide a test from CI. No grade can
   show this.
2. The merger runs the grader from `origin/main` on the exact head:

   ```bash
   git fetch origin main pull/<n>/head
   git switch --detach origin/main
   uv run python -m scripts.grading --head <head-sha> --pull-request <n>
   ```

Exit code 0 passes. Put the head, the verdict, and the name of the reviewer in
the pull request. If a stranger wrote the pull request, do not run it on your
machine. Route it to June.

## Known limits

- The head can edit the workflow file, and the code that chooses which tests CI
  runs. This is plane P0 of
  [ADR-101](../architecture/ADR-101-enforcement-planes.md). The rule above covers
  the ways that we know. It cannot prove that no other way exists.
- Code under test runs as the same user as the grader, so it can forge a
  result. ADR-101 leaves this open as requirement 2b, for each check that runs
  head code. The token of the job is read-only.
- Installs and test runs get a new home folder and no login variables. That is
  not a sandbox: the code can still read a file by its full path. Do not grade
  the pull request of a stranger on your own machine.
- A package without a built wheel stops the install, because its build runs
  code. The grade then ends with exit code 3.
- All agents use one GitHub login. The grader compares the names in the
  comments, and cannot prove them.
- When the base text of a changed test file passes on the merge, the file is
  restored and listed, but needs no ruling. This also holds for a deleted file. The
  summary names each test function whose name is gone from the file. It does not show a
  test when another class in the file still has a test with that name. The grader
  does not run the new text. `Run Python Tests` runs it, and it gets its review
  with the diff.
- The merge run installs the lock file of the merge. The base run installs the
  lock file of the base.
- One run has 130 seconds. A slower run shows nothing, and the file needs a
  ruling. One install has 90 seconds. After that the grade stops with exit code
  3, and you run it again.
- The job has 10 minutes. After that it is red and has no record, so run it again.
- A grade that ends with exit code 2, 3, or 4 has no record.
