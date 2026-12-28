# post-merge-recheck

Runs merged work again, after sign-off, under conditions the pre-merge gates do not have
(issue #8520). A pre-merge test imports the code into one process with fixtures around it.
Here the code of the merge runs on a new clone, with an empty home folder and no token, and
each step is a new process.

## What it checks

[`definitions.json`](definitions.json) holds the checks. Each one names the paths it covers.

| Kind | Condition | Fails when |
|---|---|---|
| `steps` | A restart, and data that arrives after the restart | A step gives another result than the definition expects, or prints a traceback |
| `each-file` | A cold start of each changed command or hook, two times | The same |
| `scheduled` | The first scheduled run on `main` that contains the merge | That run did not succeed and the scheduled run before the merge did |

## Verdicts

- `pass`: a check ran and nothing failed.
- `fail`: a check failed on the merge and not on its parent.
- `broken-before`: the check fails on the parent too, so the merge did not cause it.
- `pending`: the scheduled run did not happen yet.
- `uncovered`: no definition applies. It is not a pass, and the pass rate leaves it out.

## Who can change a check

The definitions come from the tip of `main`, not from the merge. A merge that changes this
folder, `scripts/recheck/`, or `scripts/ci/post_merge_recheck.py` is judged by the copy on
its parent, code and definitions both. So a worker cannot weaken the check of its own work
in the same change. It can weaken a later check, and review is what stops that.

No definition calls pytest. A definition states what a person sees from outside: an exit
code and a part of the output.

## Use

```bash
uv run python scripts/ci/post_merge_recheck.py --pr 8522 --out rows.jsonl
uv run python scripts/ci/post_merge_recheck.py --since-days 14 --until-days 7 --sample 40 \
    --out rows.jsonl
```

`--reopen` reopens the issue that a failed merge closed and adds the evidence, once per
merge. A merge that closed no issue gets the comment on its pull request. The order of the
sample is the hash of the merge commit, so nobody picks it. Dependency bots are out.

The [Post-merge Recheck](../../.github/workflows/post-merge-recheck.yml) workflow does this
each Tuesday for merges that are 7 to 14 days old. By then each weekly job ran on them.

## The seeded bad change

[`seeded-restart.patch`](seeded-restart.patch) puts the process id into the marker name of the
hook that nudges once per session. It reads like a fix for two stop events at the same time.
On 2026-12-27, at `d4915e911`, all 168 tests of the hook and the 76 tests of its classifier
passed with the patch, and `ruff` was clean. The recheck fails it: after a restart, the hook
nudges the same session again. `tests/recheck/test_recheck_check.py` keeps this result.

## First sample

On 2026-12-27, at `d4915e911`, the command read 60 of the merges of the 14 days before, in
hash order. 30 got a verdict and all 30 passed. 30 were uncovered: they changed only prose,
tests, eval data, or a module that no command here runs. The cost was 425 s of machine time,
7 s per merge, and no model token.

A pass says that the changed commands start cold and that the listed state survives a
restart. It does not say that the change does what its issue asked. The restart check with
late data covers one hook. A new service or a new store needs its own definition.
