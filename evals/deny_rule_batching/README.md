# deny_rule_batching

Measures how often an agent loses a shell call to the git commit deny rule when no commit
skips a hook (issue #8371).

The rule `Bash(git commit * -n *)` in `.claude/settings.json` stops a commit that skips the
hooks. The installed `PreToolUse` hook of context-mode (2.2.25) compares the rule with the whole
text of two kinds of call: one that starts with `git commit`, and one that feeds a heredoc to an
interpreter such as `python3`. When such a call commits and later runs `sed -n 1,8p FILE`, the
hook refuses all of it, and the agent sends the parts again.

## What it measures

`run.py` starts one real Claude Code session per run, in a new clone of this repository at one
commit. The deny rules, the instruction files, and the installed hooks are the real ones. The
clone has no remote and no git hooks, so a run cannot push. A fixture commit on top gives both
arms the same last commit. The runner removes the clone after the session, and runs no git
command in it after the session starts.

A session runs without permission prompts and is not in a jail. It gets nine variables of the
caller's environment, no GitHub login, and no SSH agent. It can still read and write files of the
user, so run only the cases in this folder. It also obeys the files of the commit, so `run.py`
refuses a commit that is not on the current branch. The runner kills the whole process group of a
session when the session ends or times out. After a stop signal it starts no new session, and it
ends when the running ones do.

- Metric: the share of runs with at least one refused call. Lower is better.
- Also recorded: the done check, the tool calls, and the cost. The done check reads the answer
  and looks for the written file. It does not look for the commit.

## Cases

`cases.json` was frozen on 2026-12-30, before the fix. The shapes come from 50 refused commit
calls in session transcripts from 2026-12-28 to 2026-12-30T15:20Z. The text of 42 is still on
disk. All 42 hold a script heredoc, and the first `-n` after the commit belongs to `sed` in 19, `grep` in
11, and `tail` in 6. The hook lets all 42 pass when the call ends at the commit.

- `named` (2): `sed -n` after a commit. The fix text may name it.
- `held-out` (3): `grep -n`, `tail -n`, and `git log -n` after a commit. The fix text must not
  name them.
- `control` (3): git alone, a diff saved to a file, and a script and a commit followed by git
  only. These must not get worse.

Two of the five gain cases start with `git commit`. None of the 42 calls had that shape, and one
later call did. Pilot runs on the unchanged baseline, one per case, showed that each gain case
meets the rule and no control does.
An earlier set of cases wrote its file without a script and did not meet the rule, so it was
replaced. Every prompt asks for few tool calls, and most name the flag. The rates here are
therefore higher than in daily work.

## Registered settings

- Model `claude-opus-5-6`, effort `medium`, through `claudex`. That model wrote all 42 calls
  above.
- 3 repetitions per arm. The baseline runs twice (A/A), and the gate uses both.
- Noise floor: `noise_floor` from `_skillopt_trust.py` over the five `named` and `held-out`
  cases, with the held-out cases as its selection set.
- The gate passes when all arms have the same valid runs of each case, the mean gain over those
  five cases is above the floor, no `held-out` or
  `control` case has more refusals or fewer finished chores, and the cost per run is at most
  1.25 times the baseline.

## Limits

- The result needs the context-mode plugin on the host. Without it no call is refused, and both
  arms score zero.
- The sessions are short and start fresh. A long session can forget the instruction.

## Run

Put the clones outside every checkout. A session also reads the instruction files of parent
folders, and `run.py` refuses such a place.

```bash
E="uv run --frozen python -m evals.deny_rule_batching"
$E.run --commit <commit> --arm a1 --sandboxes <folder> --out a1.json
$E.compare --baseline a1.json a2.json --candidate b.json
```

`run.py` exits 0 when every run is valid, 2 for wrong options, and 3 when a session failed twice
or a stop signal came.
`compare.py` exits 0 when the gate passes and 1 when it fails.
