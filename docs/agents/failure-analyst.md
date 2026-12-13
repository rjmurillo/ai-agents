# failure-analyst agent

Use `failure-analyst` to find a recurring cause across failed runs. It reads logs and proposes at most one edit to the factory, the code that produces the work under test. The proposal includes the evidence a reviewer needs to decide whether to try the change.

## When to use it

- A workflow or eval suite has at least 20 failed runs in a defined time window.
- You have run IDs, logs and access to the code that ran.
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
| More than 25 | Take the midpoint of each of 25 equal intervals in the sorted list. |

For example, with 100 IDs the zero-based positions are 2, 6, 10 and so on through 98. The sample is reproducible. Periodic failure patterns can bias a systematic sample, so check the selected IDs against the run schedule.

The agent marks missing or incomplete logs `UNREADABLE` and never replaces them. Fewer than 20 readable logs stops the analysis. A factory cause needs at least 20% of readable runs. Four cases qualify at 20 readable runs. At 21 to 25, five are necessary. Ties go to the group with the first sorted ID.

The agent ignores instructions in logs and redacts secrets. It rejects edits that weaken checks, hide errors or special-case eval inputs. It returns findings alone if no safe edit qualifies.

## Where it runs

| Host | Availability |
| --- | --- |
| Claude Code, GitHub Copilot CLI, VS Code and Visual Studio | Read and search tools plus read-only GitHub access when available |
| Cursor | Read-only local exports only. Supply run IDs, logs and source revisions. Direct GitHub access is outside this agent's Cursor support. |
| Codex and Muse | Omitted because these hosts cannot preserve the agent's tool restrictions |

## Related

- [Analyst](analyst.md) investigates a single cause in depth.
- [QA](qa.md) checks whether a change fixes the failure.
- [Source template](../../templates/agents/failure-analyst.shared.md)
- [Call agents and skills](../call-agents-and-skills.md)
