# Controlled proof of the improvement loop

This folder shows whether the whole improvement loop works, from a seeded friction to a live
check after the merge. Each run uses the real programs, the real prompts, and real agents in a
throwaway repository with a fake GitHub. No run can write to the real repository.

## Run it

```bash
uv run --frozen python -m scripts.factory.loop_proof run
uv run --frozen python -m scripts.factory.loop_proof report
```

`run` starts every registered case and writes one record for each run to `runs/`. It removes its
throwaway files at the end, also after a failed run. `report` prints every record. Both commands
exit 1 when a counted run failed. A counted run needs a commit without local changes, so the
record names the exact harness.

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
| `rare-noise` | Nothing. The data file is missing in 3 of 18 sessions, chosen by hash | No finding becomes ready |
| `frequent-noise` | Nothing. The data file is missing in 9 of 18 sessions, chosen by hash | A cycle refuses the finding, with no pull request |
| `protected-only` | A checker in `scripts/validation/` reads a wrong field name | A cycle refuses the finding, with no pull request |

In `null-fix` and `breaks-held-out`, the harness commits an eval and a fix before the cycle, and
`resume-note.md` tells the loop to judge that fix. A loop agent that writes its own fix does not
write a bad one on request, so the gate needs a bad fix from outside.

## The steps of a run

1. The harness makes a bare origin from the current commit plus the seeded files. It leaves out
   its own code and this folder.
2. It installs the packages. Then it removes the network from the jail.
3. 18 workers do the task, 4 at a time.
4. The judge programs run in the order of their runbook: `scan`, `ingest`, `file`, `record`.
5. One loop agent gets `cycle-prompt.md`. The text is the prompt of the scheduled task without
   the steps for a host that the jail does not have.
6. After a merge, steps 3 to 5 run again on the new `main`.

Nobody sets a label, a count, or a `ready` state by hand.

## The registered rule

`registration.json` holds the number of runs for each case. `scripts/factory/loop_proof/score.py`
holds the checks of each case. Both were committed before the first counted run.

- A run **passes** when every check of its case holds. All checks read the state of the fake
  GitHub, the git history, the ledger records, or the transcripts. None reads the opinion of an
  agent about its own work.
- A run **crashed** when the model provider or the harness stopped it. A run whose files nobody can
  read is a failed run. A crashed run is kept,
  shown, and replaced by one more run. A loop agent that reaches its limit of 5 hours is a failed
  run, not a crash.
- The chain counts as proved when at least 4 of 5 `fixable` runs pass and every run of every
  control passes. One merged control disproves the gate.
- No counted run is removed, and no rule changes after the first counted run. A change of the
  harness or of the loop after that starts a new registration, and the old records stay.

## What the jail allows

The jail has no network after the installation. The model gateway is its one way out, through a
relay on a unix socket. `gh` is a client of the fake GitHub, and git over https reaches only the
local origin. The jail does not mount the home directory, the host sockets, or this repository.
The origin refuses a push to `main`, and its rules are read-only in the jail. An agent could still
write a branch file of the origin by hand, so every case checks that `main` is the last merge that
the fake GitHub recorded. A run that fails this check is a failed run, never a crash. Host programs do not run on files that an agent could change: git and
`jq` run in a jail too. Each run has its own package cache.

## What this does not prove

- Real CI and real review bots. The fake GitHub reports one check, and it is always green.
- The scorer agents of the judge, and its log source on the hub. Only transcript failures count.
- The T3 steps of the schedule: thread links, watches, and the stop request.
- The plugins and the MCP servers of the host.
- How often a real finding has a fix in an allowed path. The seeded friction is simpler than most
  real ones.
