# post-merge-recheck

Runs merged work again, after sign-off, under conditions the pre-merge gates do not have
(issue #8520). A pre-merge test imports the code into one process with fixtures around it.
Here the code of the merge runs on a new clone, with an empty home folder and no token in its
environment, and each step is a new process.

## What it checks

[`definitions.json`](definitions.json) holds the checks. Each one names the paths it covers.

| Kind | Condition | Fails when |
|---|---|---|
| `steps` | A restart, and data that arrives after the restart | A step gives another result than the definition expects, or prints a traceback |
| `each-file` | A cold start of each changed command that builds an `ArgumentParser`, and of each changed hook, two times, under the paths that the definition names | The same |
| `scheduled` | The first scheduled run on `main` that contains the merge | Never. A failed run holds other merges too, so it goes to a person |

A step also fails when it runs for more than 60 s or prints more than 16 MiB.

## Verdicts

- `pass`: a check that ran a step passed, and nothing failed.
- `fail`: a step passed on the parent, failed on the merge, and still fails the same way on
  `main`.
- `fixed-since`: the same, but the step does not fail on `main` any more.
- `needs-person`: something is wrong and the recheck cannot say that the merge did it:
  - A scheduled run failed or never finished.
  - A new command has no parent result.
  - A command needs a module that this environment can lack.
  - `main` fails with another output now.
  - A check ran a file before the merge and does not run it after.
  - The merge also changed the recheck.
- `broken-before`: the check fails on the parent too, so the merge did not cause it.
- `scheduled-run-only`: the scheduled run after the merge passed, and no other check covers it.
- `pending`: the scheduled run did not happen yet.
- `uncovered`: no definition applies.
- `error`: the recheck of this merge stopped, and no other check of it failed. The note names
  the checks that finished. The other merges still run.

The pass rate counts `pass` against `pass`, `fail`, and `fixed-since`. The rest is out of it.
So is `scheduled-run-only`, because such a run can never fail a merge.
Only `fail` reopens an issue. Three results make the run red, and the failure alert reports
that: `fail`, `error`, and a failed check that a person must judge, because the merge also
changed the recheck or a later merge changed the check. The other verdicts are only in the summary of a green run, so a person has to read it each week.

## Who can change a check

The definitions come from the tip of `main`, not from the merge. A merge that changes the
recheck gets the copy on its parent, code and definitions both. So a change to a definition or
a verdict does not judge itself. These paths belong to the recheck:

- this folder, `scripts/recheck/`, the command, and its workflow
- the scripts that it imports: `scripts/__init__.py`, `scripts/redact_secrets.py`,
  `scripts/cli_exec.py`, and `scripts/ci/merge_tree_materialization.py`
- a file that Python would import in place of one of these or before it

This does not stop a worker who attacks the recheck on purpose:

- The code that sends a merge to its parent comes from the tip of `main`. A merge that
  changes that code can let itself through. Review is the control. `CODEOWNERS`
  names an owner for each of these files, but `main` does not wait for the owner's approval.
- The code of a merge runs as the same user as the recheck. It could read the token of the
  job, which can only read, or change files that the next merges of the same run use. This
  also holds for a merge that `main` took back since then, because the sample keeps it. On
  the runner that code has no `sudo` and no container, and it reaches only the hosts that
  the workflow names. A step that ends takes its group of processes with it, but a child
  that leaves the group stays. It can still run while the job uploads the rows.
- `pyproject.toml` and `uv.lock` choose the packages of the Python that runs the recheck. A
  merge that changes them does not go to its parent's copy, because that copy runs in the
  same environment.
- A later merge can change a definition before the weekly run reads an earlier merge. The
  recheck then runs both: the new definition, so that a corrected check counts at once, and
  the one from before the merge, with `(old)` after its name. A failure of the old one makes
  the run red and goes to a person, but it does not reopen an issue.

No definition calls pytest. A definition states what a person sees from outside: an exit
code and a part of the output.

## Use

The recheck runs the code of each merge as you. Run it only where that code can read nothing
private, or for merges that you trust.

The Python that runs the recheck must not have the project installed, because an installed
copy would answer for the clone. The command refuses one that does.

```bash
export UV_PROJECT_ENVIRONMENT="$HOME/.cache/recheck-venv"
uv sync --frozen --extra dev --no-install-project
"$UV_PROJECT_ENVIRONMENT/bin/python" scripts/ci/post_merge_recheck.py --pr 8522 --out rows.jsonl
"$UV_PROJECT_ENVIRONMENT/bin/python" scripts/ci/post_merge_recheck.py \
    --since-days 14 --until-days 7 --sample 40 --out rows.jsonl
```

`--pr 8522 --report rows.jsonl` reopens the issue that a failed merge closed and adds the evidence.
It does this once per merge when the account of the workflow reports. Give it the `--pr`, or
the window, the sample, and the `--day`, of the run that wrote the rows. The day is
today or one of the 7 days before it, because the workflow keeps the rows that long. It asks
GitHub for those merges again and refuses a row of another one, because the rows come from a
job that ran merged code. A false row can still fail a merge that the sample holds. An issue
that a person or another merge closed last stays closed. A merge that closed no issue gets
the comment on its pull request.

The order of the sample is the hash of the merge commit, so nobody picks it. The sample holds
each merge that a bot did not open, factory work or not, because no field of a merge says
which one it is.

The [Post-merge Recheck](../../.github/workflows/post-merge-recheck.yml) workflow does this
each Tuesday for merges that are 8 to 14 days old. By then each weekly job ran on them. One
job runs the merged code and can only read. A second job can write, runs no merged clone, and
asks GitHub which issues the merge closed.

## The seeded bad change

[`seeded-restart.patch`](seeded-restart.patch) names the marker of the hook that nudges once
per session with `hash()` in place of `sha256`, in all three copies of the hook. It reads like
a cleanup that saves an import. Python salts the hash of a string per process, so the name
changes at every start.

Measured on 2026-12-28 at `afea3d449`, with the patch on a branch of its own. The commit and
push hooks accept it. So do CodeQL, the duplicate-code check, the hook contract check, and the
check of the generated agents. The
[test workflow](https://github.com/rjmurillo/ai-agents/actions/runs/52387247459) reported on
all 99,012 tests, of which it skips 230 with or without the patch. 10 fail with the patch and
pass without it, and no other result changes. All 10 are tests of this recheck that run this
same patch, so no other test finds the defect. No reviewer read the patch, because it had no
pull request.

The recheck fails the patch: after a restart, the hook nudges the same session again.
`tests/recheck/test_recheck_check.py` keeps the same defect on a small job.

## First sample

On 2026-12-28, at `4893d384d`, the command read 60 of the merges since 2026-12-13, in hash
order. 28 of the 28 judged merges passed, and none of them rests on a scheduled run alone. 31
were uncovered: they changed only prose, tests, eval data, or a module that no definition
names. The recheck does not look for the commands that import such a module. One needs a
person: #8523 removed a command that the check runs, which was its purpose. The cost was
133 s of machine time, 5 s per checked merge, and no model token. The same 60 merges took
345 s in an earlier run that day.

A pass says that the changed commands start cold and that the listed state survives a
restart. It does not say that the change does what its issue asked. The restart check with
late data covers one hook, and one more restart check covers the program that starts the
registered hooks. A new service or a new store needs its own definition. Two
scheduled workflows have none: this one, and `pr-maintenance.yml`, whose last scheduled run
was on 2026-08-16.
