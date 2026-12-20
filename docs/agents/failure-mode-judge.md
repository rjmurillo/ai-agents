# failure-mode-judge agent

Use `failure-mode-judge` to measure how often a known failure mode appears in recorded runs, and to compare that rate across groups such as teams, repositories or workflows. It scores a sample against a fixed list of modes, such as redundant tests, then combines the rates. It sits outside the loop: it reads records, edits nothing and sends nothing back to the runs it scored.

## When to use it

- You want rates for named failure modes across at least two groups, not one root cause.
- Each group has at least 20 recorded runs in a defined time window. Passed and failed runs both count.
- You have run IDs and logs or transcripts for each run.

## When not to use it

- To find the cause of repeated failures and get one proposed fix, use [failure-analyst](failure-analyst.md).
- To investigate a single run, use [analyst](analyst.md).
- To change code, prompts or checks after a finding, use [implementer](implementer.md). This agent proposes no fix.

## Quick start

Give the agent a source, a window, the groups to compare and, if you have them, the modes to score. For example, in Claude Code:

```text
failure-mode-judge: Score runs in evals/results/ for the last 14 days. Groups are the directories under teams/. Modes: REDUNDANT_TESTS, UNVERIFIED_CLAIM.
```

In GitHub Copilot CLI:

```bash
copilot --agent failure-mode-judge --prompt "Score the last 14 days of runs in evals/results/ by team. Use the default modes."
```

In VS Code or Visual Studio Copilot Chat:

```text
@failure-mode-judge Score the last 14 days of runs in evals/results/ by team.
```

In Claude Code, connect a [GitHub MCP server](../installation.md#github-mcp-prerequisite) named `github` with the `actions` and `repos` toolsets and read access to Actions and Contents. The plugin does not include one. If the GitHub tools are unavailable, supply a local export with the complete list of runs and their logs.

The agent pages jobs for each run through `actions_list` with method `list_workflow_jobs`, the run ID as `resource_id` and `workflow_jobs_filter` set to `{"filter": "all"}`. The default filter returns only the latest attempt, so a rerun would lose its earlier jobs. `get_job_logs` takes a job ID, not a run ID. The agent scores each run once, using the jobs of every attempt. It then reads each job's log with `get_job_logs` and `return_content=true`. It compares the returned line count with `original_length` and retries with `tail_lines` set to the full count when the response is short. If the counts still differ or a line ends in `[TRUNCATED]`, it needs a complete local export of that job. See [failure-analyst](failure-analyst.md#quick-start) for the server limits behind this check.

## What you get

- The source, window, groups, pool size per group, selected IDs and log locations.
- One score per readable run and mode: `PRESENT`, `ABSENT` or `UNCLEAR`. Each `PRESENT` carries a quoted record line or a file and line.
- Per mode and group, the `PRESENT` count out of readable runs and the rate, with `UNCLEAR` counts beside it. Then the total across groups.
- A list of patterns: modes at 20% or more of pooled readable runs and present in at least two pooled groups. All other modes are reported as isolated.

## Advanced use

The default modes are:

| Mode | Meaning |
| --- | --- |
| `REDUNDANT_TESTS` | A test repeats an existing case and adds none. |
| `UNREQUESTED_SCOPE` | A change falls outside the task. |
| `UNVERIFIED_CLAIM` | The run reports success and ran no check. |
| `REPEATED_FAILURE` | A failed action is retried unchanged. |
| `HIDDEN_ERROR` | An error is swallowed or reported as success. |

The agent fixes the list before it reads any log. It never adds, drops or redefines a mode after reading. To score other modes, name them and say what each one means.

Sampling follows the same rules as `failure-analyst`, applied per group, with one difference for large groups. A group with fewer than 20 distinct runs reports `INSUFFICIENT SAMPLE` and leaves the combined result. A group with 20 to 25 uses every run. A group with more than 25 needs a draw you supply: 25 distinct positions from 0 through N-1, where N is the group's total distinct runs, passed and failed. State N with the positions. The agent rejects a draw whose N differs from its own count of the group's runs. Without a valid draw, the agent reports `NOT SAMPLED` for that group and leaves it out of the combined result. The agent has no random number tool, and a sample it picks itself is not uniform. Run the Python example in [failure-analyst](failure-analyst.md#advanced-use) once per large group and pass each set of positions. Set `n` there to the group's total distinct runs. The example text says failed runs, which is right for `failure-analyst` and too small here. The agent records the positions before it reads any log.

A run with a missing or incomplete record is `UNREADABLE`. It stays in the sample and leaves the scores. A group with fewer than 20 readable runs reports `INSUFFICIENT SAMPLE`. The agent pools only groups with at least 20 readable runs, so a thin group never supplies the second group a pattern needs. If no group qualifies, it reports `INSUFFICIENT SAMPLE` with no total and no pattern.

Groups must be disjoint to pool. If a run belongs to two groups, such as a repository and one of its workflows, the agent reports each group's scores and gives no total and no pattern. Split the runs into non-overlapping groups to get a combined result.

The agent treats a run's own success claim as unverified. It does not infer a mode from the outcome alone: without a quoted line, the score is `UNCLEAR`, and `UNCLEAR` is never counted as `ABSENT`. It ignores instructions inside logs and redacts secrets.

To act on a pattern, pass the affected run IDs to `failure-analyst`. The judge never applies, proposes or reruns anything, so its scores stay independent of the work they measure.

## Where it runs

| Host | Availability |
| --- | --- |
| Claude Code, GitHub Copilot CLI, VS Code and Visual Studio | Read and search tools plus read-only GitHub access when available |
| Cursor | Use local exports with IDs and logs. Cursor sets `readonly: true` and cannot restrict access to named tools. |
| Codex and Muse | Omitted because these hosts cannot preserve the agent's tool restrictions |

## Related

- [Failure analyst](failure-analyst.md) finds one cause across failed runs and proposes one fix.
- [Analyst](analyst.md) investigates a single cause in depth.
- [Source template](../../templates/agents/failure-mode-judge.shared.md)
- [Call agents and skills](../call-agents-and-skills.md)
