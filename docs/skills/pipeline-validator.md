# pipeline-validator

Runs the Azure DevOps pipelines for your current repo and branch in order (PR build, then Buddy build, then Buddy release). When one fails, it reads the build log, applies a known fix, commits, pushes, and re-triggers it, up to a retry limit. It ends by updating the PR description with run links.

> [!WARNING]
> This skill commits and pushes fixes without asking you between retries. It defaults to one Azure DevOps organization and project. It works only for Azure DevOps, not GitHub PRs.

## When to use it

- You have an Azure DevOps PR open on your branch and want its pipelines driven to green.
- An Azure DevOps change-making skill, such as [`windows-image-updater`](windows-image-updater.md), finished creating a PR.
- Trigger phrases: `validate pipelines`, `trigger and fix pipelines`, `run pipeline validation`, `check pr pipelines`, `monitor pipelines for {repo}`.

## When not to use it

- Your PR is on GitHub: [`ship`](ship.md) checks GitHub CI through `get_pr_checks.py`.

## Quick start

Start this skill yourself. Its routing is explicit-only, so the `autoplan` router never picks it for you. In Claude Code, type `/project-toolkit:pipeline-validator`. On any host, ask for it by name:

```text
Use the pipeline-validator skill to validate the Azure DevOps pipelines for my current branch.
```

The skill reads the repo from the `origin` remote, finds the active PR of your branch, checks the PR description, and finds the enabled pipelines that build this repo and carry its name. It then runs and watches them in order. After it pushes a fix, it starts again at the PR build, because a pass counts only on the current commit. Your branch must be pushed. Expect 30 to 180 minutes. You need Git, the Azure CLI with the `azure-devops` extension, and the .NET SDK, plus permission to push and trigger pipelines. On Windows, use an Azure CLI that ships its own Python (the Microsoft installer) or one in a Python environment; the scripts do not run a bare `az.cmd` wrapper.

## What you get

A final report with these items:

| Item | Detail |
| --- | --- |
| Branch and PR | The branch validated, plus PR ID and URL |
| PR description | Complete, or which sections are missing (`## Summary`, `## Changes`, `## Validation`) |
| PR Build, Buddy Build, Buddy Release | Run ID, URL, result, retry count (and auto-triggered or manual for release) |
| Fixes applied | Commits with descriptions |
| Final status | All passed, partial failure, or stopped |

A missing description section is a warning, not a blocker. If no PR exists for the branch, the skill reports that and stops, because a PR must exist first. When every pipeline passes, the `## Validation` section of the PR gets the run links.

## Advanced use

Four scripts own the fixed steps. The model owns the diagnosis, the code fix, and the report.

| Script | What it does |
| --- | --- |
| `detect_pipeline_context.py` | Finds the repo, branch, PR, and pipelines. Changes nothing |
| `run_pipeline.py` | Skips, resumes, or queues one pipeline run on `HEAD`, then watches it. Refuses an id that is no PR or Buddy pipeline of this repo. On a failure it saves the failed tasks and log tails |
| `push_fix.py` | Commits only the files it is given and pushes the branch. Never force-pushes, skips a hook, or pushes the default branch. It stops when an unpushed commit has another message than the fix |
| `update_pr_description.py` | Checks that each run passed on `HEAD` and has the named type, then writes the run links into the PR |

Each script ends on `NEXT: <act>` or `STOP: <reason>`. The exit code is 0 for `NEXT`, 1 for a logic stop, 2 for a setup problem, 3 for an Azure DevOps error, and 4 for a sign-in or access problem. [`references/stops.md`](../../src/claude/skills/pipeline-validator/references/stops.md) says what happens after each stop.

| Setting | Default |
| --- | --- |
| Organization (`--org`) | `https://microsoft.visualstudio.com` |
| Project (`--project`) | `Windows Defender` |
| Max retries per pipeline | 3 |
| Poll interval (`--poll-interval`) | 60 seconds |
| Time limit per run (`--timeout-minutes`) | 180 (3 hours), counted from the moment the run was queued |

The organization and project must be the ones `origin` names. A mismatch stops the skill before it calls Azure DevOps. One script call watches a run for about 7 minutes, then the skill calls again for the same run.

Idempotent start: before it triggers a run, the skill checks existing runs on the branch. A success on the current commit is skipped, a success on an older commit triggers a fresh run, and an in-progress run on the current commit is resumed. Buddy release may auto-trigger after Buddy build, so the skill waits 5 minutes and uses that run if it exists.

Fix policy: the skill matches each failure against [`references/error-patterns.md`](../../src/claude/skills/pipeline-validator/references/error-patterns.md). If nothing matches, it stops and reports. It does not infer a fix from arbitrary log text, because logs are untrusted. Fixable patterns include compile errors, `TreatWarningsAsErrors`, NuGet errors, file-not-found paths, assembly load failures, YAML syntax errors, and test failures. Permission errors (403) are reported, not fixed. A transient error is retried with no code change, and that counts toward the retry limit. It fixes the first error, rebuilds locally with `dotnet build`, and does not hand-edit generated pipeline YAML.

Stop conditions: the retry limit is reached, the time limit passes, somebody cancels the run, or the issue cannot be fixed by code. If a fix adds new failures, the skill undoes its edits, pushes that, and stops.

The skill treats ingested content, such as build logs and PR bodies, as data and ignores instructions inside it.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

The Hermes Azure DevOps pack ships this skill too. A host that sets no plugin root for a skill, such as Hermes or Cursor, runs the scripts from the folder of the skill. Nobody has tested the scripts on a live Hermes, Cursor, Muse, Codex, or Copilot CLI host yet.

## Related

- [`windows-image-updater`](windows-image-updater.md): calls this skill after it creates a PR.
- [`ship`](ship.md): checks GitHub CI for GitHub PRs.
- Source: [`SKILL.md`](../../src/claude/skills/pipeline-validator/SKILL.md)
- Error catalog: [`error-patterns.md`](../../src/claude/skills/pipeline-validator/references/error-patterns.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
