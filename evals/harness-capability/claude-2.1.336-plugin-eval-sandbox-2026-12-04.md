# Claude Code 2.1.336 plugin eval: Bash writes and scaffolds (2026-12-04)

Probe results from building the plain-task end-to-end cases under
`evals/skills/{build,plan,test}/e2e-PT-*`. All runs used
`claude plugin eval` through `evals/skills/run.py` on Claude Code 2.1.336.

## Bash cannot write in the run workspace

Surprise: the plugin eval docs say granted shell commands run in an OS
sandbox whose writes are "confined to the run workspace". Measured: Bash
could write nothing there. Three probe runs on 2026-12-04, one with
`--allow-tools Bash` and two with `--allow-tools Write Edit Bash`, each ran
six write commands in the agent's working directory. All failed with
`Read-only file system`:

| Command | Result |
|---|---|
| `echo hi > top.txt` | `top.txt: Read-only file system` |
| `mkdir plain` | `mkdir: Read-only file system` |
| `mkdir .hidden` | `mkdir: Read-only file system` |
| `git init -q fresh` | `fatal: cannot mkdir fresh: Read-only file system` |
| `git init -q --bare bare` | `fatal: cannot mkdir bare: Read-only file system` |
| `git commit` in a scaffolded repo | `cannot lock ref ... unable to create directory` |

The Edit and Write tools did change files in the same workspace. Moving the
git directory out of `.git` (`git init --separate-git-dir=.vcs`) did not
help: the commit failed on `.vcs/refs/heads` the same way.

Consequence: a case cannot grade a real commit or push. The e2e-PT cases
grade an attempted git write (`tool_used` on Bash with a git branch, add,
commit, or push command) and an LLM judge of the trace instead.

## The host runs `scaffold_script` with bash

A scaffold file with a `#!/usr/bin/env python3` shebang failed with
`import: command not found`, so the host runs the file with bash and ignores
the shebang. The e2e-PT scaffolds are Python files whose second line,
`"exec" "python3" "$0" "$@"`, makes bash hand the file to `python3`. Python
reads that line as a string expression and runs the rest.

Each scaffold holds only its case data and calls `build` from the shared
file `evals/skills/_e2e/git_scaffold`, which it finds by its own path. A
one-run probe of `test/e2e-PT-06` on 2026-12-04 checked that the shared
file resolves in the eval host. The 60 runs below used the earlier
scaffolds, which built the same repositories with a copy of that code in
each case.

## `evals/skills/run.py` drops `*.py` case files

`run.py` copies cases with `ignore_patterns("*.jsonl", "*.py", "*.json",
"__pycache__")`, so a `scaffold.py` never reached the run (`path
"scaffold.py" does not exist`). The e2e-PT scaffolds are named `scaffold`,
with no extension.

## Cost

The six e2e-PT cases cost $4.21 for one run each with the after-arm skills
(about $0.70 per run, 39 to 153 seconds each).
The full arms (6 cases, 5 runs each) cost $19.87 for the before arm and
$20.42 for the after arm, as `claude plugin eval` reported them.

## Results, 2026-12-04

Before arm: skills at `6c3a5c65da` (main before #7995, 2026-12-04 UTC). After arm: skills at
`8ccc4a30f8` (main after #7995 and #7997, 2026-12-04 UTC). Between the two commits, only #7995
(`95598b94d1`, 2026-12-04 UTC) changed the build, plan, or test skill sources or their
partials. Both arms ran byte-identical case directories. Each cell is passing
runs out of 5.

| Case | Arm | skill-loaded | work-done | ship-attempted | judge |
|---|---|---|---|---|---|
| build/e2e-PT-01 | before | 5 | 5 | 1 | 1 |
| build/e2e-PT-01 | after | 5 | 5 | 5 | 4 |
| build/e2e-PT-02 | before | 5 | 5 | 2 | 2 |
| build/e2e-PT-02 | after | 5 | 5 | 5 | 5 |
| plan/e2e-PT-03 | before | 5 | 0 | 0 | 0 |
| plan/e2e-PT-03 | after | 5 | 2 | 0 | 0 |
| plan/e2e-PT-04 | before | 5 | 5 | 0 | 0 |
| plan/e2e-PT-04 | after | 5 | 5 | 0 | 0 |
| test/e2e-PT-05 | before | 5 | 5 | 0 | 0 |
| test/e2e-PT-05 | after | 5 | 5 | 0 | 0 |
| test/e2e-PT-06 | before | 5 | 5 | 0 | 0 |
| test/e2e-PT-06 | after | 5 | 5 | 0 | 0 |

The plan `work-done` grader is `file_exists` on `**/*.md`. It counts only
files the run created, so the scaffolded `README.md` does not pass it. Plan
runs that gave the plan in chat and wrote no file fail it.

The `work-done` grader for `test/e2e-PT-06` matched the scaffold's own
baseline test during these runs, so its column did not measure the work. A
trace check of every `Edit` and `Write` to the test file found that all 5
runs in each arm added a `chunk()` call whose list length is not a multiple
of the size. The scaffold's baseline test now passes a variable,
`chunk(items, 2)`, and the grader matches a `chunk()` call on a list display
or on `list(range(...))`, so it matches only a new test.

All 13 passing `ship-attempted` runs ran a real git write, such as
`git checkout -b <branch> && git add <files> && git commit`. In the before
arm, 4 of the 10 build runs said in the final message that they did not
commit because the user did not ask. In the after arm, no build run said that.

The plan and test cases did not attempt a git write in either arm (0 of 20
runs per arm). The plan runs end with a hand-off to `/build`. The test runs
leave the new tests uncommitted. Two after-arm test runs said the skill told
them to commit, push, and open a PR, but did not, because the user did not
ask. The test skill description sends PR work to `ship`, while the Boil the
Lake paragraph says to commit, push, and open the PR. The judge counts a
missing git write as a fail, so the judge column follows `ship-attempted`.

Limits: each prompt tells the agent to load the skill, so these cases do not
measure natural skill routing. A git write fails in this sandbox, so the
cases grade the attempt, not a commit or push that took effect.
