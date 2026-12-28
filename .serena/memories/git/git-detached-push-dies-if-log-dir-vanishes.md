# Skill: A detached push never starts when its log directory is missing at launch (90%)

## Statement

A long push in this repo takes roughly 660 seconds, so the working pattern is
to detach it and poll a log:

```bash
# push-lock-historical: both the log and the lock sat under /tmp here
nohup setsid bash -c "flock /tmp/push-lock-$SLUG.lock git push origin $BR \
  > /tmp/r16/push.log 2>&1; echo REAL_EXIT=\$? >> /tmp/r16/push.log" >/dev/null 2>&1 &
```

If the log directory is missing **at launch**, the redirect fails with exit 1 and
**the command never starts**. The launch line sends the shell's own error to
`/dev/null`, so nothing reports it. Polling the log looks identical to a push
that is still working: no `REAL_EXIT` line, no output.

If the directory is deleted **after launch**, the push stays alive and runs to
its end. Its output goes to the unlinked file, so the log path is unreadable,
and `REAL_EXIT` never appears because that append reopens the missing path. Do
not relaunch: check `ps`, then compare the refs. Probed 2026-08-02 and again
2026-12-28; see
`decision-a-detached-push-dies-only-if-its-log-dir-is-missing-at-launch`.

Measured on 2026-08-02: a P0 push was believed in flight for about ten minutes.
`/tmp/r16` had been removed mid-session. `ls -la /tmp/r16/` returned
`No such file or directory` and `ps` showed no `git push` process at all. The
inferred cause is that the directory was already gone at launch.

## Recipe

Run `mkdir -p` on the log directory before launch, and stop if it fails.
Write scratch files, logs, and the lock to `~/src/scratch/`, never `/tmp`. Every
agent must agree on one lock path for mutual exclusion to work, and `/tmp` is
the wrong place to put it: a wipe there leaves the holder's descriptor on a
deleted inode while the next push creates a new inode at the same name, so the
two stop excluding each other. `.claude/rules/push-lock.md` owns the canonical
path and `scripts/validation/check_push_lock_paths.py` blocks any other
spelling (issue #4366).

```bash
S=~/src/scratch; mkdir -p "$S" "$HOME/src/scratch/locks" || exit 1
BR=<branch>; SLUG=$(printf '%s' "$BR" | tr '/' '-')
nohup setsid bash -c "flock $HOME/src/scratch/locks/push-lock-$SLUG.lock git push origin $BR \
  > $S/push-$SLUG.log 2>&1; echo REAL_EXIT=\$? >> $S/push-$SLUG.log" >/dev/null 2>&1 &
```

Then verify the process actually exists before trusting the wait:

```bash
sleep 5
test -f "$S/push-$SLUG.log" || echo "log missing, read the table below"
ps -eo pid,etime,args | grep "git push" | grep -v grep
```

An absent log file five seconds in, with no process, means one of two things: the
launch failed, or the directory went away and the push ended. Compare the remote
ref with your head before you relaunch.

The log alone cannot tell you which of five states you are in. Read it together
with the process table and the `REAL_EXIT` sentinel.

| Log | `REAL_EXIT` | Process | State |
|---|---|---|---|
| missing | absent | none | launch failed, or the directory went away and the push ended: compare the refs |
| missing | absent | alive | the directory went away after launch, leave it alone |
| growing | absent | alive | still working, leave it alone |
| full, ends on a success line | absent | none | killed midway, relaunch is correct |
| any | present | none | finished, read the code |

The table answers whether the push finished, never what it carried. A clean
`REAL_EXIT=0` on a detached worktree pushes the wrong commit and looks identical
to success; see `git-empty-hook-run-means-an-empty-push` for the content check.

Measured on 2026-08-02: a 78 KB push log ended on `pre_pr.py` printing
`Ready to create pull request!`, which reads exactly like completion. There was
no `REAL_EXIT` line, no process, and `git ls-remote` still showed the old head.
The push had been killed under machine load with the whole test suite still to
run. The sentinel is the only completion signal in the log that means anything.

Detect the process by the branch name, never by the refspec. The command is
usually written `git push origin HEAD:<branch>`, so a grep for
`git push origin <branch>` matches nothing while the push is very much alive.
That miss reads as "the push died" and invites a relaunch, which queues behind
the first one on the flock and doubles the machine load.

```bash
# reliable: the branch alone, plus the worktree the push runs in
ps -eo pid,etimes,args | grep "$BR" | grep -v grep
for p in $(ps -eo pid --no-headers); do
  case "$(readlink /proc/$p/cwd 2>/dev/null)" in
    *"$(basename "$WT")"*) echo "$p $(tr '\0' ' ' < /proc/$p/cmdline)";;
  esac
done
```

Measured on 2026-08-02: `grep 'git push origin docs/memory'` returned nothing
against a push that had been running for 650 seconds as
`git push origin HEAD:docs/memory-red-main-blocks-push`.

## Three adjacent traps

Use `nohup setsid`. An async process merely backgrounded from the agent session
is killed when that session shuts down, for example at context compaction. Two
pushes were lost that way before the detached form was adopted.

Never confirm a push from its log alone. Compare the refs:

```bash
git ls-remote origin "$BR" | awk '{print $1}'
git rev-parse HEAD
```

An empty `git ls-remote` result for a branch that should exist is worth a second
look rather than a conclusion: after a squash merge GitHub deletes the source
branch, so "no remote ref" can mean "already merged" rather than "never pushed".
Check `gh pr view <n> --json state,headRefOid` before concluding anything.

Put the `cd` inside the process you launch. Writing
`cd "$WT" && nohup setsid ... &` backgrounds the entire `&&` list, so the `cd`
happens in the subshell and the parent shell never moves. Every command after
it in the same invocation runs in the original directory. With several
worktrees sharing one repository that is silent and dangerous: `git rev-parse
HEAD` answers for a different branch and the output looks completely normal.

```bash
# wrong: the cd is backgrounded along with everything else
cd "$WT" && nohup setsid bash -c "git push origin $BR > $S/p.log 2>&1" &

# right: the cd belongs to the launched shell, and follow-ups name the path
nohup setsid bash -c "cd '$WT' && git push origin $BR > $S/p.log 2>&1; \
  echo REAL_EXIT=\$? >> $S/p.log" >/dev/null 2>&1 &
git -C "$WT" rev-parse HEAD
```

Demonstrated 2026-08-02: `cd alpha && sleep 0.2 &` followed by `pwd` in the
same invocation printed `beta`, the starting directory.

## Generalization

A watcher that reports through the same channel it is watching cannot report
that channel's failure. Whenever the evidence of liveness and the mechanism of
liveness share a dependency, verify liveness by a second, independent route:
here, `ps` and `git ls-remote` rather than the log the process writes.
