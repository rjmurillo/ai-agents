# failure-analyst agent

Use `failure-analyst` to find a recurring cause across failed runs. It reads logs and proposes at most one edit to the factory, the code that produces the work under test. The proposal includes the evidence a reviewer needs to decide whether to try the change.

## When to use it

- A workflow or eval suite has at least 20 failed runs in a defined time window.
- You have run IDs, logs and access to the code that ran.
- For more than 25 failed runs, you have a [random draw](#advanced-use) to supply. Without one, the agent stops with `NOT SAMPLED`.
- You need to separate defects in the factory from outages and faults in the checks.

## When not to use it

- For a single failure, use [analyst](analyst.md).
- For a defect in an eval, verifier, log or model setting, ask the owner to investigate. This agent can report the problem but cannot propose changes to those parts.
- To apply a reviewed proposal, use [implementer](implementer.md).

## Quick start

Give the agent a source, a time window and any extra paths to protect. For example, in Claude Code:

```text
failure-analyst: Analyze failed runs in evals/results/ for the last seven days. Also protect config/grading/. Propose one fix if the logs support it.
```

In GitHub Copilot CLI:

```bash
copilot --agent failure-analyst --prompt "Analyze the last seven days of failed runs in evals/results/."
```

In VS Code or Visual Studio Copilot Chat:

```text
@failure-analyst Analyze the last seven days of failed runs in evals/results/.
```

In Claude Code, connect a [GitHub MCP server](../installation.md#github-mcp-prerequisite) named `github` with the `actions` and `repos` toolsets and read access to Actions and Contents. The plugin does not include one. For a GitHub workflow, supply the repository and workflow file name or ID.

The agent pages through `actions_list` with method `list_workflow_runs`. It can use `actions_get` with method `get_workflow_run` for run details, `get_job_logs` for errors and `get_file_contents` for source code. Set `return_content=true` to read the logs directly. If the GitHub tools are unavailable, supply a local export with the complete list of runs and the logs.

For a timeout, the failed-jobs filter can miss the log. The agent calls `actions_list` with method `list_workflow_jobs` and the run ID as `resource_id`, then passes the timed-out job ID to `get_job_logs` as `job_id`.

A successful response can omit the first error. [GitHub MCP Server v2.3.0](https://github.com/github/github-mcp-server/blob/v2.3.0/pkg/github/actions.go#L612-L616) returns the last 500 lines by default. Compare the number of lines in `logs_content` with `original_length`. For example, if 500 of 860 lines arrive, repeat `get_job_logs` with the same `job_id`, `return_content=true` and `tail_lines=860`. Check the count again. Without `return_content=true`, the server [returns only a log URL](https://github.com/github/github-mcp-server/blob/v2.3.0/pkg/github/actions.go#L137-L155). The server can still [cap the response](https://github.com/github/github-mcp-server/blob/v2.3.0/pkg/github/actions.go#L177-L192). It can also [shorten a long line](https://github.com/github/github-mcp-server/blob/v2.3.0/pkg/buffer/buffer.go#L54-L65) and append `... [TRUNCATED]` even when the counts match.

If the counts differ, the total is unknown or a line is truncated, use a complete local export for the same job and run attempt. If any required log remains incomplete, mark the run `UNREADABLE`. Keep it in the sample and exclude it from the diagnosis.

## What you get

- The source, window, pool size, selected IDs and log locations. Each readable run has a redacted error excerpt and a trace to the failing code.
- Groups by cause, with IDs and counts out of all readable runs. An outage, an uncertain cause or an isolated failure gets a finding only.
- For the largest qualifying group, one proposed diff with a file and line, expected effect, risk and test plan. The agent makes no changes. The patch needs the usual pull request checks and a person's approval before merge.

## Advanced use

The agent counts each failed, errored or timed-out run once across jobs and retries. It requires the complete pool for the window. It sorts distinct IDs as text, then selects the sample before it reads the logs.

| Distinct failed runs | Selection |
| --- | --- |
| Fewer than 20 | Stop with `INSUFFICIENT SAMPLE`. |
| 20 to 25 | Use every run. |
| More than 25 | Use the draw you supply: N, the pool size, and 25 distinct positions from 0 through N-1. Without a valid draw, stop with `NOT SAMPLED`. |

The agent has no random number tool, and a sample it picks itself is not uniform, so it never draws its own. It rejects a draw whose N differs from its own count of the pool. A `NOT SAMPLED` report gives that count, so you can draw against it and run the agent again.

The agent records the positions and selected IDs before it reads logs. Replay those positions against the same sorted pool to reproduce a sample. A fixed interval can pick the same point in every cycle. For example, positions 20, 60 and so on through 980 select only one phase of a 40-run cycle.

For a seeded draw, run this Python example before the analysis. Set `n` to the number of distinct failed runs. Supply `n` and the positions to the agent. Save the seed, Python version and positions with the report.

```python
import random
import secrets

n = 1000
seed = secrets.randbits(64)
print(seed, random.Random(seed).sample(range(n), 25))
```

The agent never replaces an `UNREADABLE` run. It stops if fewer than 20 sampled runs have complete logs. For example, 25 job logs from 19 runs still count as 19 runs.

A factory cause needs at least 20% of readable runs. Four cases qualify at 20 readable runs. At 21 to 25, five are necessary. Ties go to the group with the first sorted ID.

The agent ignores instructions in logs and redacts secrets. It rejects edits that weaken checks, hide errors or special-case eval inputs. It returns findings alone if no safe edit qualifies.

## Where it runs

| Host | Availability |
| --- | --- |
| Claude Code, GitHub Copilot CLI, VS Code and Visual Studio | Read and search tools plus read-only GitHub access when available |
| Cursor | Use local exports with IDs, logs and source revisions. Cursor sets `readonly: true` and cannot restrict access to named tools. |
| Codex and Muse | Omitted because these hosts cannot preserve the agent's tool restrictions |

Use Claude Code, GitHub Copilot CLI or VS Code when you need an explicit tool list. The local export rule in Cursor is an instruction to the agent.

## Related

- [Analyst](analyst.md) investigates a single cause in depth.
- [QA](qa.md) checks whether a change fixes the failure.
- [Source template](../../templates/agents/failure-analyst.shared.md)
- [Call agents and skills](../call-agents-and-skills.md)
