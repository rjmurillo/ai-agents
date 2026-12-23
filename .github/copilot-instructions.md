# GitHub Copilot Instructions

> **IMPORTANT**: File minimal. Cut context bloat. Detail in AGENTS.md.

## Global Behavioral Steering

For cross-harness behavior rules, local Copilot sessions can also read
`~/.copilot/copilot-instructions.md`. AGENTS.md remains this repository's
primary reference for ai-agents-specific rules.

Copilot Cloud cannot read local dotfiles. If you have access to Richard's
dotfiles repo, use the branch-agnostic fallback link in Key Documents.

## Agent Delegation for Complex Tasks

Multi-step tasks, specialized expertise, big context → prefer delegation via `#runSubagent` rather than inline handling.

| When to Delegate | Agent | Example Prompt |
|------------------|-------|----------------|
| Multi-step coordination | `orchestrator` | "Implement OAuth 2.0 with tests and docs" |
| Codebase exploration | `analyst` | "Investigate why cache invalidation fails" |
| Architecture decisions | `architect` | "Design the event sourcing pattern for orders" |
| Implementation work | `implementer` | "Implement the UserService per approved plan" |
| Plan validation | `critic` | "Review the migration plan for gaps" |
| Security review | `security` | "Assess auth flow for vulnerabilities" |

**Why delegate:**

- Context window efficient (agent start fresh)
- Specialized prompts + constraints
- Focused results to synthesize

**Delegation pattern:**

```text
#runSubagent orchestrator "Help me implement feature X end-to-end"
```

**Keep inline:** Simple single-file edits, quick lookups. No specialized reasoning needed.

## Primary Reference

**Read AGENTS.md FIRST** for full instructions:

- Session protocol (blocking gates)
- Agent catalog + workflows
- Directory structure
- GitHub workflow requirements
- Skill system
- Memory management
- Quality gates

**Path**: `../AGENTS.md` (repo root)

Before changing hooks, hook generators, agents, skills, instructions, rules, or
runtime scripts shared by Claude Code and Copilot CLI, load
`agent-harness-reference`. Execute contract changes through
`ai-agents-portability-campaign`. Do not infer one harness from another.

## Project Memory

Use `memory-search` to recall prior work and `memory` (gate) before changing
existing behavior. Use `memory` to save durable findings. These skills use
available project-scoped tools and repository files. This checkout keeps
its project corpus in `.serena/memories/`.

## Serena Code Navigation

For code navigation, initialize Serena once when its tools are available:

1. `serena/activate_project` if no project is active
2. `serena/initial_instructions`

**Check for**: Tools prefixed `serena/` or `mcp__serena__`

**If unavailable**: Skip Serena. Reference AGENTS.md for context.

## Critical Constraints (Quick Reference)

> **Full Details**: `../.agents/governance/PROJECT-CONSTRAINTS.md`

| Constraint | Source |
|------------|--------|
| Python first (.py preferred, PowerShell grandfathered) | ADR-042 |
| No raw gh when skill exists | usage-mandatory |
| No logic in workflow YAML | ADR-006 |
| Verify branch before git operations | `templates/agents/implementer.shared.md` |
| No project-wide HANDOFF.md; use per-issue handoffs | ADR-014 |

## Session Protocol (Quick Reference)

> **Full Details**: `../templates/agents/implementer.shared.md` (start/end checklists), `../.claude/rules/session-logs.md` (optional session log mechanics)

**Session Start:**

1. Init Serena (if available)
2. Read the latest per-issue handoff in `.project-toolkit/sessions/handoffs/` when issue context exists
3. Verify branch: `git branch --show-current`
4. Create a JSON session log only when explicitly opting in

**Session End:**

1. Update per-issue handoff when work remains
2. Use `memory` for verified findings worth retaining
3. Run scoped markdownlint on changed files (ADR-043)
4. Validate an existing JSON session log when one is staged or supplied

## Gotchas (non-obvious, save cycles)

Traps that recur across PRs and cannot be inferred from the code: the PR
description gate, the four portability checkers, taste-lints, optional
session-log validation, the suppression and ratchet gates, and the eval harness.

**Read `.agents/governance/GOTCHAS.md` before your first push on a branch.**

They live there rather than here so the detail is not paid for on every turn,
and so the Claude and Copilot entry points cite one source instead of drifting
apart. Add new ones there.

## Key Documents

1. **AGENTS.md** - Primary reference (read first)
2. `.claude/rules/session-logs.md` - Session log mechanics (optional)
3. `.agents/governance/PROJECT-CONSTRAINTS.md` - Hard constraints
4. `.agents/AGENT-SYSTEM.md` - Full agent details
5. **Global behavioral steering**: `~/.copilot/copilot-instructions.md` (local) or [`rjmurillo/ubuntu-machine-config/app-configs/copilot/copilot-instructions.md`](https://github.com/rjmurillo/ubuntu-machine-config/blob/HEAD/app-configs/copilot/copilot-instructions.md) (Copilot Cloud; requires repo access)

---

**Full docs, workflows, examples, best practices → [AGENTS.md](../AGENTS.md).**
