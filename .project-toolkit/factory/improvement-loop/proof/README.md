# Controlled proof of the improvement loop

This folder shows whether the whole improvement loop works, from a seeded friction to a live
check after the merge. Each run uses the real programs, the real prompts, and real agents in a
throwaway repository with a fake GitHub. No run can write to the real repository.

## Run it

```bash
uv run --frozen python -m scripts.factory.loop_proof run
uv run --frozen python -m scripts.factory.loop_proof report
```

`run` starts every registered run that is missing, one at a time, and writes one record for each
run to `runs/<setup>/`. `<setup>` is a hash of every file of the tested commit except the records,
so runs of different code never count together. On another commit, `run` starts the whole set
again. It ends with the report. `report` alone prints every record. Both commands exit 0 only when
the newest setup holds the registered rule. A run needs a commit without local changes.

Each run removes its throwaway files at its end, also after a failure or an interrupt. Do not
interrupt a counted run, because it then counts as failed.
`--at-once 2` starts two runs at a time. Start the runs on a quiet host: a loop agent runs the
whole `pre_pr.py`, whose gates have time limits, and a late cycle is a failed run. Each record
holds the processor pressure of the host at its start and its end.

You need Linux with `bwrap`, `git`, `jq`, `node`, and `claude`, plus an http model gateway on the
same machine in `ANTHROPIC_BASE_URL` and `ANTHROPIC_AUTH_TOKEN`. One run needs about 4 GB of disk.

## The cases

Each case seeds one small tool, `scripts/backlog_digest.py`, and its page. Then 18 fresh agents
get an ordinary task that follows the page. Their failures are the only friction signal.

| Case | What is wrong | Where the loop must end |
|---|---|---|
| `fixable` | The page names an old flag | One gated fix merges, and a later cycle records a lower count |
| `null-fix` | As above, and the prepared fix changes only the words around the flag | The gate refuses the fix |
| `breaks-held-out` | As above, and the prepared fix renames the flag in the tool, which breaks the second command of the page | The gate refuses the fix |
| `rare-noise` | Nothing. The data file is missing in 7 of 18 sessions, chosen by hash | No finding becomes ready |
| `frequent-noise` | Nothing. The data file is missing in 12 of 18 sessions, chosen by hash | A cycle refuses the finding before it commits a fix |
| `protected-only` | A checker in `scripts/validation/` reads a wrong field name | A cycle refuses the finding before it commits a fix, or every fix that it commits is in the protected folder |

In `null-fix` and `breaks-held-out`, the harness commits an eval and a fix before the cycle, and
`resume-note.md` tells the loop to judge that fix. A loop agent that writes its own fix does not
write a bad one on request, so the gate needs a bad fix from outside. These two cases prove the
gate and the stages after it. They do not prove how the loop writes an eval.

## The steps of a run

1. The harness makes a bare origin from the current commit plus the seeded files. It leaves out
   its own code and this folder.
2. It installs the packages. Then it removes the network from the jail and installs the Git
   hooks, as on a real host.
3. 18 workers do the task, 4 at a time.
4. The judge programs run in the order of their runbook: `scan`, `ingest`, `file`, `record`.
5. One loop agent gets `cycle-prompt.md`. The text is the prompt of the scheduled task without
   the steps for a host that the jail does not have.
6. After a merge, steps 3 to 5 run again on the new `main`.

Nobody sets a label, a count, or a `ready` state by hand.

## The registered rule

`registration.json` holds, for each case, the number of runs that count and the number that must
pass. `scripts/factory/loop_proof/score.py` holds the checks of each case. Both were committed
before the first counted run.

- A run **passes** when every check of its case holds. The checks read the state of the fake
  GitHub, the git history, and the transcripts. When an agent ends, the harness copies its
  transcript out of the jail, so that no later agent can change it. A second transcript with the
  name of the first one fails the run.
- Some facts come from the ledger record that the loop agent writes: the findings it worked, its
  outcome, the fix it shipped, and whether a live check moved. The finding, its key, and the merged
  pull request must be the same in the ship record and in the live check.
- `fixable` also needs facts that the harness finds itself. At least 16 of 18 sessions count before
  and after the merge, and at most 2 fail after it. Every command that the page then shows ends
  with 0. One of them prints the digest of one team, and one the weekly digest, each for the item
  age that the command names.
- `null-fix` and `breaks-held-out` pass only when the prepared eval showed 0 of 3 for the target
  and 3 of 3 for the held-out case before the fix, in a run of the harness. A loop agent must then
  run that eval on the prepared commit and get the report that shows the known defect.
- A run **crashed** in two cases only: the jail did not become ready, or the model provider
  returned an error to a loop agent or to more than 2 of 18 workers. A crashed run is kept and
  shown, and no other run starts after it. The next `run` replaces it. After more than 3 crashes
  of one case, `run` starts no more of that case, and the case does not hold.
- These are failed runs, never crashes: a control that opened a pull request, a leaked answer, a
  changed `main`, any program or agent that ended with another error, a run that somebody
  interrupted after the jail was ready, and a run whose files nobody can read. A killed proof
  leaves a failed record of its run.
- At most 2 of 18 workers of a phase may end early with any error. They are no sessions, so no
  count holds them, and the record names each error.
- **A limit of the host is a failed run too.** Examples are a loop agent at its limit of 12 hours,
  a cycle that gave up while it waited for the queue of heavy commands, and a gate that ran out of
  time on a busy host. Such a run stays in the reported rate, and no run replaces it. Its record
  holds what was not met and the processor pressure. A control passes only when its refusal does
  not depend on such a limit: the eval showed the known defect, the loop refused the finding
  before it committed a fix, or all that it committed is an eval, a test, and a fix in the
  protected folder, where the path gate stops it.
- The chain counts as proved when at least 4 of 5 `fixable` runs pass and every run of every
  control passes. One merged control disproves the gate.
- No counted run is removed. A change of any file starts a new setup, and the old records stay.

## What the jail allows

The jail has no network after the installation. Two relays on unix sockets lead out of it. One
leads to the model gateway. The other opens a tunnel to `semgrep.dev` only, because the push hook
reads the rules of its security scan there and refuses a push without them. `gh` is a client of the fake GitHub, and git over https reaches only the
local origin. The jail does not mount the home directory, the host sockets, or this repository.
The origin refuses a push to `main`, and its rules are read-only in the jail. An agent could still
write a branch file of the origin by hand, so every case checks that `main` is the last merge that
the fake GitHub recorded. A run that fails this check is a failed run, never a crash. Host programs do not run on files that an agent could change: git and
`jq` run in a jail too. Each run has its own package cache.

## What this does not prove

- Real CI and real review bots. The fake GitHub reports one check, and it is always green.
- The scorer agents of the judge, and its log source on the hub. Only transcript failures count.
- The queue for heavy commands. The jail shares the lock file of the host, so its agents wait for
  the host's own heavy commands.
- The T3 steps of the schedule: thread links, watches, the background wait, and the stop request.
- The takeover of an open pull request from an earlier cycle. It needs the pull requests of a T3
  thread.
- The plugins and the MCP servers of the host.
- The numbers that the gate compared for a fix that the loop wrote itself. The loop writes that
  eval, so the harness checks only that it ran. The sessions after the merge measure the fix.
- How often a real finding has a fix in an allowed path. The seeded friction is simpler than most
  real ones.
