# plan

Turns a spec into milestones and atomic tasks. You get dependency ordering, a risk register, S/M/L sizing, and a list of what is out of scope. The plan is saved as a versioned artifact.

Three folded modes (ADR-131 Amendment 2026-12-08) also live here: the planner workflow, which drafts, reviews, executes, or resumes a plan file one numbered step at a time; the requirements interview, which grills you on a design or audits a spec for ambiguity; and execution plans, which keep a versioned plan with progress and a decision log. They were the `planner`, `requirements-interview`, and `execution-plans` skills.

## When to use it

- You have spec output or an issue and need to know what ships in what order.
- You say `plan how to build this`, `break this into milestones`, `decompose this spec`, or `plan this work`.
- You want to run, review, or resume a plan file: `run the planner workflow`, `execute the plan at plans/X.md`, or `resume execution`. The skill loads `references/planner.md` and runs `planner.py` or `executor.py` from the skill's planner scripts folder.
- You want to be interviewed on requirements, `interview me on this`, or want a spec audited for ambiguity. The skill loads `references/requirements-interview.md` and runs `spec_audit.py` from the skill's interview scripts folder for an audit.
- You want to create or update an execution plan: `create execution plan` or `update plan progress`. The skill loads `references/execution-plans.md`.
- You have already run [`spec`](spec.md).

## When not to use it

- You have not decided what to build: use [`spec`](spec.md).
- You are ready to write code: use [`build`](build.md).

## Quick start

In Claude Code, after a plugin install, run:

```text
/project-toolkit:plan 42
```

In a Claude Code session inside a checkout of this repository, drop the prefix: `/plan`. In GitHub Copilot CLI, name the skill with a slash in your prompt, such as `Use the /plan skill to ...`. The argument can be spec output or an issue number, such as `42`.

With no argument, it looks for recent spec output in the conversation. If it finds none, it asks what to plan.

> [!NOTE]
> If no `/spec` output exists for the work, the skill stops and sends you to [`spec`](spec.md) first. Planning an ungated idea produces milestones for work nobody asked for. You can override this by asking explicitly to plan an ungated idea.

## What you get

| Section | Contents |
| --- | --- |
| Milestones | Numbered, each with exit criteria |
| Tasks per milestone | Atomic, with acceptance criteria and S/M/L sizing |
| Dependency graph | What blocks what, what can run in parallel |
| Risk register | Risk, likelihood, impact, mitigation |
| Deferred items | Explicitly out of scope for this plan |

Sizing is by complexity (S, M, L), never by time. The plan is persisted with the execution-plans procedure in `references/execution-plans.md` instead of staying in the conversation.

Hand-off (ADR-123): Writes `execution-plan` under `plans/active/` through `references/execution-plans.md`. Next: [`build`](build.md). `metadata.inputs` and `metadata.outputs` in the skill's frontmatter declare the same data.

## Advanced use

**Process.** One check comes first when the work changes the public API of a .NET library that others reference, or an HTTP contract with outside callers. The skill reads the matching reference in [`software-engineering-library`](software-engineering-library.md). It then gives the contract design and the compatibility check their own tasks. The skill runs seven steps:

1. Read the spec or issue.
2. Map sub-problems to existing code with Grep and Glob. If three tool calls surface nothing useful, it stops searching, reasons from first principles, and documents what it tried.
3. The skill breaks the spec into independently shippable milestones, sequenced by dependency, with parallel opportunities flagged.
4. The skill splits each milestone into atomic, verifiable tasks with done definitions.
5. The execution-plans procedure (`references/execution-plans.md`) persists the plan.
6. The `analyst` agent runs a pre-mortem: what fails first, which dependencies are fragile, which assumptions are untested.
7. The `critic` agent validates the plan.

**Evaluation axes.** The critic checks scope integrity, dependency ordering, risk coverage (every P0 risk has a mitigation), estimate confidence, and reversibility.

**Principles.** Tasks read as intent, not implementation detail. The skill follows an observe, orient, decide, act loop. It questions each requirement before sequencing it, and does not reopen a frozen spec.

**Planner workflow verdicts.** The review phase ends with a critic verdict of `APPROVED`, `APPROVED_WITH_CONCERNS`, `NEEDS_REVISION`, or `BLOCKED`. On `APPROVED` or `APPROVED_WITH_CONCERNS`, the plan is ready for execution. On `NEEDS_REVISION`, return to the planning phase. On `BLOCKED`, stop and report the blocker to the user before you plan again.

**Planner workflow agents.** The agents the scripts name are `comment-analyzer` and `critic` for plan review, `implementer` for code, `analyst` for failures, `qa` for reconciliation, and `code-reviewer` for post-implementation review. Codex and Muse Code don't install the read-only agents `analyst`, `comment-analyzer`, and `code-reviewer`, because those hosts can't enforce a read-only tool list. When a named agent isn't installed, the coordinator runs that step in the current session with the same brief. For a review step, it reports findings and doesn't edit code.

**Planner workflow docs milestones.** A milestone whose files are all `*.md` or `*.rst` and that holds docs pages goes to a docs skill, not an agent. The coordinator, or a general-purpose subagent it starts, loads the skill and follows it. A new README or ARCHITECTURE scaffold uses the `technical-writing` skill, from `references/codebase-documenter.md`, which stops at placeholders. A new README with project content: the `technical-writing` skill scaffolds it from `references/codebase-documenter.md`, then fills it. An edit to an existing docs page, including an existing README, uses `technical-writing`. A milestone for agent prompts or `SKILL.md` files goes to the implementer agent instead. The coordinator edits `CLAUDE.md` index entries directly, in any milestone.

**Chaining.** Run [`spec`](spec.md) before it and [`build`](build.md) after it. [`autoplan`](autoplan.md) routes Feature-tier requests through all three.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

## Related

- [`spec`](spec.md): produces the input.
- [`build`](build.md): implements the tasks.
- Source: [`SKILL.md`](../../src/claude/skills/plan/SKILL.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
