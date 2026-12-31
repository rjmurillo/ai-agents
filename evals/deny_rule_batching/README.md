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
clone has its own Git objects, no remote, and no git hooks. A fixture commit on top gives both
arms the same last commit. The runner removes the clone after the session, and runs no git
command in it after the session starts.

Each session exposes Bash as its only built-in tool and uses strict MCP configuration. Bash
runs in Claude Code's Linux sandbox with an empty eval network allowlist, a per-session temp
directory, and read access limited to the clone, temp files, and system paths for programs and
libraries. Claude Code can also honor network grants from the host's trusted settings.
The sandbox strips the listed Claude credentials from Bash. The CLI keeps its gateway
connection for model calls. If the sandbox cannot start, the session fails. Permission prompts
and unsandboxed retries are disabled.

The CLI loads trusted user settings and executes the real deny hook outside the shell sandbox.
Run the checked-in cases with trusted settings, hooks, and commits. Keep sandbox exclusions
and extra filesystem and network grants out of the settings used by the eval. The runner refuses a commit
outside the current branch and kills the session process group when the session ends or times out.
After a stop signal it starts no new session and waits for active sessions to finish.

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
- The gate passes when all of these are true:
  - The three arms have one model, effort, and hook version. Both baselines are at one commit,
    and the candidate is at another.
  - All arms have the same valid runs of each case.
  - The mean gain over those five cases is above the floor.
  - No `held-out` or `control` case has more refusals or fewer finished chores.
  - The cost per run is at most 1.25 times the baseline.

## Limits

- The result needs the context-mode plugin on the host. Without it no call is refused, so a
  session that does not list the plugin is not valid. Each row records the plugin version.
- A session that is not valid runs once more. The summary counts these runs in `retried`.
- A call that ends at the commit can still be refused: a message or a script in the same call can
  hold ` -n `. No case measures this.
- An unfinished chore in a `named` case does not fail the gate. The report shows it.
- The sessions are short and start fresh. A long session can forget the instruction.

## Run

Put the clones outside every checkout. A session also reads the instruction files of parent
folders, and `run.py` refuses a place below an `AGENTS.md`, `CLAUDE.md`, or `CLAUDE.local.md`.
The user's own Claude settings folder still applies, equally to all arms.
Use Linux with Claude Code 2.1.358 or later via `claudex`, plus the dependencies for
[Claude Code's Bash sandbox](https://code.claude.com/docs/en/sandbox-setup).

Both baseline arms use the commit before the fix. The candidate arm uses the commit with it.
The three arms can run at the same time.

```bash
E="uv run --frozen python -m evals.deny_rule_batching"
$E.run --commit <baseline-commit> --arm a1 --sandboxes <folder> --out a1.json
$E.run --commit <baseline-commit> --arm a2 --sandboxes <folder> --out a2.json
$E.run --commit <candidate-commit> --arm b --sandboxes <folder> --out b.json
$E.compare --baseline a1.json a2.json --candidate b.json
```

`run.py` exits 0 when every run is valid, 2 for wrong options, and 3 when a session failed twice
or a stop signal came.
`compare.py` exits 0 when the gate passes and 1 when it fails.
