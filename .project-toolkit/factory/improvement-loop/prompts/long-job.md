# Long job

A command can wait for hours in a host queue. A harness stops a command at its own time
limit, and the run then loses the result. Run each `pre_pr.py` and each `git push` of a
cycle as a job. A job does not stop with the command that started it.

1. Start it: `uv run python scripts/factory/improvement_loop.py job-start --name <name>
   -- <command>`. When the host has a queue for heavy commands, put its command first in
   `<command>`. On a host that several lanes share, the queue is
   `python3 scripts/factory/heavy_turn.py -- <command>`. It takes the lock itself, so put no
   `flock` on that same lock file around it. Put a time limit inside the turn:
   `-- timeout -k 30 <seconds> <command>`. End the name with the short commit SHA, such as
   `gate-1a2b3c4`: a result counts only for the commit that the job ran on. Exit 1 means that
   a job with this name still runs: start no second one, go to step 2.
2. Wait for it: run `uv run python scripts/factory/improvement_loop.py job-wait --name
   <name>` as a background command of the harness. In T3, give its task ID to
   `t3_background_wait` before you end the turn. The scheduler then skips the next cycle
   and does not start it in this thread while this one waits.
3. Read the `state`:
   - `finished`: `exit_code` is the command's result. `tail` holds the end of its `log`.
   - `running` (exit 3), or the harness stopped the wait: do step 2 again. A `running`
     report with a `tail` means that a signal stopped the job, but a process of it still
     lives. When three more waits give the same report, take the host exit.
   - `lost` (exit 3): the host stopped the job. Start it again, once. When it is lost
     again, take the host exit.

A check that stops only at its own time limit says nothing about the fix. Run the job
again, once. For a `git push`, put `env PYTHON_CPU_COUNT=1` directly before `git push`: the
hook then runs the `pre_pr.py` gates one at a time, without the time limit of their worker
pool. That limit is 210 s. When it runs out while a gate has no result, in the hook on a host,
it grows once with the 1-minute load per CPU, to at most 420 s. A pooled run started directly,
in CI or in a detected container keeps 210 s. When the same check stops at its own time limit again:

- Only `Count Ratchets` in `pre_pr.py` can go on, and only when gate conditions 1 to 3 hold
  and both `job-wait` reports say `"only_ratchets_at_limit": true`. Three required checks
  of the PR run its parts together: `Check whole-tree count ratchets (blocking)`,
  `Run Python Tests` and `Validate PR`.
  `prompts/ship.md` says what the PR body names and what the merge waits for.
- With `false`, never go on. The log lists each blocking check below its last `RESULT:` line.
  A finding there, or `count ratchet(s) failed` in the log, is a result about the fix:
  take the fail path of `prompts/gate.md`, or correct it and commit. After a correction
  that changes behavior or a file that the eval reads, rerun the same eval on the new
  commit. Then apply all four conditions of `prompts/gate.md` to that commit.
- When each blocking check only stopped at a time limit, missed a tool, or could not reach a
  remote, take the host exit. A failed `npm ci` takes it too.

Host exit: when this run has an open PR, close it with a comment that names the cause. Go
to record with outcome `error` and mark nothing: never mark a finding attempted for a busy
host.
