# Agents

An agent is a specialist with one job, such as research, design review, or testing. You give it a task in plain language. It works in its own context and hands back a result in a fixed shape, such as a verdict or a plan.

Each page below covers one agent: when to use it, a prompt you can copy, what you get back, and how advanced users chain it with other agents.

The prompts on these pages use sample PR numbers and file paths. Replace them with your own.

New here? Read [Agents and skills](../agents-and-skills.md) for how the two fit together, then [Call agents and skills](../call-agents-and-skills.md) for the exact syntax on your host.

## Pick an agent by task

| You want to | Use |
| --- | --- |
| Hand off a multi-step job and let the toolkit pick the specialists | [`orchestrator`](orchestrator.md) |
| Find the root cause of a bug or research a question | [`analyst`](analyst.md) |
| Write code from an approved plan | [`implementer`](implementer.md) |
| Review a design or write an ADR | [`architect`](architect.md) |
| Stress-test a plan before you build it | [`critic`](critic.md) |
| Review a diff before you commit | [`code-reviewer`](code-reviewer.md) |
| Test that a change works for real users | [`qa`](qa.md) |
| Threat-model a change or review it for security | [`security`](security.md) |
| Break an epic or PRD into milestones and small tasks | the [`plan`](../skills/plan.md) skill |
| Get a blunt priority call or a go or no-go verdict | [`high-level-advisor`](high-level-advisor.md) |
| Hear the strongest case against your idea | [`independent-thinker`](independent-thinker.md) |
| Write a PRD or spec | the [`spec`](../skills/spec.md) skill |
| Fix a merge conflict | [`merge-resolver`](merge-resolver.md) |
| Learn from a finished session | [`retrospective`](retrospective.md) |
| Find why many runs fail and get one proposed fix | [`failure-analyst`](failure-analyst.md) |
| Score sampled runs against fixed failure modes and compare groups | [`failure-mode-judge`](failure-mode-judge.md) |

## All agents

Agents fall into four roles. Coordinators route and judge other work. Strategic agents set direction. Executors produce code, tests, and reviews. Support agents research, explain, and clean up.

### Coordinators

| Agent | Use it to |
| --- | --- |
| [`critic`](critic.md) | Stress-test a plan and get a ready-or-revise verdict |
| [`orchestrator`](orchestrator.md) | Route a multi-step task through the right agents, end to end |

### Strategic

| Agent | Use it to |
| --- | --- |
| [`architect`](architect.md) | Review system design, weigh trade-offs, and write ADRs |
| [`high-level-advisor`](high-level-advisor.md) | Get a ruthless priority call or a go or no-go verdict |
| [`independent-thinker`](independent-thinker.md) | Challenge assumptions with evidence and argue the other side |
| [`roadmap`](roadmap.md) | Decide what to build and why, and rank epics by value |

### Executors

| Agent | Use it to |
| --- | --- |
| [`code-reviewer`](code-reviewer.md) | Review a diff for bugs, project conventions, and duplicated logic |
| [`devops`](devops.md) | Design or fix CI/CD pipelines, builds, and deployment |
| [`implementer`](implementer.md) | Write production code and tests from an approved plan |
| [`merge-resolver`](merge-resolver.md) | Resolve merge conflicts using history and commit intent |
| [`pr-test-analyzer`](pr-test-analyzer.md) | Check whether a pull request's tests cover the change |
| [`qa`](qa.md) | Verify a change works for users, beyond passing tests |
| [`security`](security.md) | Threat-model a change and gate security-sensitive PRs |
| [`silent-failure-hunter`](silent-failure-hunter.md) | Find swallowed errors and unsafe fallbacks in a change |
| [`type-design-analyzer`](type-design-analyzer.md) | Rate how well new types protect their invariants |

### Support

| Agent | Use it to |
| --- | --- |
| [`analyst`](analyst.md) | Research root causes, unknowns, and feasibility before you build |
| [`code-simplifier`](code-simplifier.md) | Simplify code you just wrote without changing what it does |
| [`comment-analyzer`](comment-analyzer.md) | Check that code comments are accurate and still true |
| [`failure-analyst`](failure-analyst.md) | Find the top root cause across 20 to 25 failed runs and propose one fix |
| [`failure-mode-judge`](failure-mode-judge.md) | Score 20 to 25 runs per group against fixed failure modes and show patterns across groups |
| [`retrospective`](retrospective.md) | Turn a finished session into root causes and lessons |

## Retired agents

Ten agents are removed. Nine of them had 0 or 1 invocations in the 60 days to 2026-12-01, counted from the hub request log with eval sessions excluded (owner decision D4). `negotiation` moved to another repository. To restore one, revert the commit that removed it and run `build_all.py`. A delegation to a removed agent fails, so use the replacement where one exists:

- `debug`: use [`analyst`](analyst.md) to find the root cause, then [`implementer`](implementer.md) to fix it.
- `janitor`: use [`code-simplifier`](code-simplifier.md) for cleanup and simplification.
- `dependency-auditor`: use [`security`](security.md) for risk review. Dependabot and the dependency-review workflow cover version and advisory checks.
- `quality-auditor`: use the [`quality-grades`](../skills/quality-grades.md) skill.
- `skillbook`: use the [`memory`](../skills/memory.md) skill. The `skillbook` CLI for the policy registry stays.
- `milestone-planner`: use the [`plan`](../skills/plan.md) skill to break an epic into milestones.
- `task-decomposer`: use the [`plan`](../skills/plan.md) skill to split a milestone or PRD into atomic tasks.
- `explainer`: use the [`technical-writing`](../skills/technical-writing.md) skill for explainers and documentation, or the [`spec`](../skills/spec.md) skill for a PRD or spec.
- `issue-feature-review`: use the [pr maintainer decision](../skills/pr.md) skill on the issue.
- `negotiation`: moved out of this repository to the `ubuntu-machine-config` repository, where it installs as a personal agent for Claude Code and Copilot CLI. No agent here replaces it.

## Related

- [Skills](../skills/README.md): the reusable workflows agents run.
- [Agent catalog](../agent-catalog.md): the generated table of every agent template, with line counts.
- [Plan, implement, and review with a team of agents](../plan-implement-review.md): agents working together on one change.
