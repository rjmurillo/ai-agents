# debug

Finds the root cause of a bug, crash, or flaky test, then fixes it and checks the fix. It runs one fixed order: understand, reproduce, prove the cause, fix, verify. It calls other skills for the parts they own, and a script refuses a step that has no evidence.

## When to use it

- A test, build, command, page, or service fails, hangs, or gives a wrong result, and you do not know why.
- A test fails only sometimes.
- Something worked before and does not work now.
- You want to know why something happens, with proof, and no code change.
- You say `debug this`, `find the root cause`, `why does this fail`, `this test is flaky`, or `it worked yesterday`.
- A test fails, is flaky, or is slow, and you want the cause found and fixed.

## When not to use it

- You want a feature, a rename, or a planned change. Use [`build`](build.md).
- You want a survey of a codebase that is not failing. Use [`analyze`](analyze.md).
- In this repository, a red gate, a blocked push, or a hook failure starts with [`ai-agents-debugging-playbook`](ai-agents-debugging-playbook.md), which lists the known causes.

## Quick start

In Claude Code, after a plugin install, run:

```text
/project-toolkit:debug tests/test_export.py fails about one run in four
```

In a Claude Code session inside a checkout of this repository, drop the prefix: `/debug`. There, the skill takes the name of Claude Code's own `/debug` command. In GitHub Copilot CLI, name the skill with a slash in your prompt, such as `Use the /debug skill to ...`.

Ask a question ("why does this fail?") and the skill reports the cause and a proposed fix. It changes no source file. Ask for a fix and it carries on to the end.

## What you get

A short report: the cause at a file and line, the experiment that proves it, the fix, and the same command shown failing before and passing after. The report ends with a verdict:

| Verdict | Meaning |
| --- | --- |
| `PROVEN` | The script ran every command the verdict rests on. The agent still judges whether a result matches its prediction |
| `ATTESTED` | At least one step rests on something the agent typed, such as what a dashboard showed. The same holds for a fix outside the tree, or code outside git. The script prints one `TYPED:` line for each reason |
| `UNPROVEN` | A step has no evidence. The script prints one `GAP:` line for each |

## Advanced use

`debug_record.py` keeps the evidence. It runs the commands itself and stores the result in `.project-toolkit/scratch/debug/record.json`. Pass `--record PATH` to keep a second bug apart, or to reach the record from another worktree. Keep a second record and any `@PATH` file in the same folder, because a new file elsewhere in the repository counts as a change. When `AI_AGENTS_ARTIFACT_ROOT` is set, every repository shares one default record, so pass `--record` for each bug. Any text value can be `@PATH`, which reads the text from a file, so log text never passes through a shell. The record can hold log text, so the script puts a `.gitignore` beside the default record.

| Command | What it does |
| --- | --- |
| `start` | Opens a record with the expected result, the actual result, and a pattern that only the symptom prints. `NO_GIT:` says why git finds no repository |
| `run --as before\|experiment\|after -- CMD` | Runs the command `--count` times (default 3) and counts how often the symptom shows |
| `observe` | Records something no command can print |
| `hypothesis`, `resolve` | States a claim with two different predictions, then judges it by a later experiment |
| `cause` | Records the root cause. Each citation must exist: `PATH:LINE`, `commit:SHA`, or `run:ID` |
| `fix` | Records the fix. The script refuses it until the cause is proven |
| `check --gate cause\|done` | Prints the verdict and the gaps. `done` also prints `CHANGED:` with the files that differ between the red and the green run |

The script refuses these shortcuts:

- An experiment that ran before its prediction.
- A fix checked with a different command, folder, or timeout. For `observe`, the `--source` text must be the same before and after.
- Code that changed after the last green run. A commit of the same code is not a change. The script does not see a later edit to a file that git ignores, or to code outside git. Run other tests before the green run, because a file that they write counts too.
- A judged hypothesis that is judged again.
- Too few clean runs. For a test that failed 5 of 20 runs, it asks for 11 clean runs, which keeps the chance of luck under 5 percent if the true failure rate is the observed one. A small sample gives a poor estimate, so raise `--count` for the red runs. For a check that failed every time, it asks for 2. The lowest failure rate that the record holds sets the number, so a rare failure seen in an earlier attempt still counts. One exception: for a fix outside the tree or outside git, clean runs after the last red run do not lower that rate.
- A clean rerun that follows a failed run of the same code, even after a second `fix` entry. When the run failed for a reason outside the code, record `fix` again with `--outside-tree WHY`; the verdict is then `ATTESTED`.
- A fix in a file that the check itself writes. `run` lists such files after `NOT_COUNTED:`.

Exit codes: 0 when the step is recorded or the gate holds, 1 when the evidence does not hold, 2 for a usage error, an unreadable record, a git failure, or a command that cannot start. If git fails after a run ends, the record keeps that run as an `experiment`. It does not count as a `before` or `after` run, so run it again.

`debug_rules.py` holds the gate rules, `debug_tree.py` names the exact code that a run saw, `debug_process.py` runs one command with a time limit, and `debug_store.py` keeps the record file. None of them writes to your git index or history. An uncommitted change inside a submodule is not visible to them: commit it there first. The snapshot needs git 2.34 or later. The skill also ships `references/instruments.md`, which maps each kind of symptom (tests, regressions, logs, CI, browser, containers, git state, hangs, network, data, production) to a first command and a common trap.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

## Related

- [`git-advanced-workflows`](git-advanced-workflows.md): finds a breaking commit with bisect and recovers lost work.
- [`context-optimizer`](context-optimizer.md): distills a log that is too large to read.
- [`observability`](observability.md): queries agent event logs.
- [`chestertons-fence`](chestertons-fence.md): finds why code exists before a fix removes it.
- [`build`](build.md) and [`test`](test.md): own a larger fix and the merge gates.
- Source: [`SKILL.md`](../../src/claude/skills/debug/SKILL.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
