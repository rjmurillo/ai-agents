# AI Agents: Multi-Agent Toolkit for Claude Code and GitHub Copilot CLI

AI Agents is an open-source multi-agent toolkit for software development with Claude Code, GitHub Copilot CLI, and VS Code Copilot Chat. An orchestrator routes work across 21 specialized agents, including analyst, architect, code-reviewer, implementer, critic, QA, security, and DevOps, to plan, build, review, and ship code with explicit handoffs and quality gates at each stage.

Built for platform teams, engineering managers, and organizations that want AI-assisted development with real governance: plan-to-ship lifecycle skills (`spec`, `plan`, `build`, `test`, `review`, `ship`) in both CLIs, run as slash commands in Claude Code, review gates and a session protocol in both CLIs, and ADR-steered agent behavior. Optional cross-session memory is available via Serena. Install from the plugin marketplace with `/plugin marketplace add rjmurillo/ai-agents` then `/plugin install project-toolkit@ai-agents`, in Claude Code or Copilot CLI. Apache 2.0 licensed.

[![Ask DeepWiki](https://deepwiki.com/badge.svg)](https://deepwiki.com/rjmurillo/ai-agents)

![GitHub commits since latest release](https://img.shields.io/github/commits-since/rjmurillo/ai-agents/latest)
![GitHub commit activity](https://img.shields.io/github/commit-activity/w/rjmurillo/ai-agents)
![CodeRabbit Pull Request Reviews](https://img.shields.io/coderabbit/prs/github/rjmurillo/ai-agents)

![Spec-to-Implementation Validation](https://github.com/rjmurillo/ai-agents/actions/workflows/ai-spec-validation.yml/badge.svg)
![Python Tests](https://github.com/rjmurillo/ai-agents/actions/workflows/pytest.yml/badge.svg)
![CodeQL Analysis](https://github.com/rjmurillo/ai-agents/actions/workflows/codeql-analysis.yml/badge.svg)

## Why AI Agents

- **Orchestrated specialists.** An orchestrator routes work to specialist agents (`analyst`, `architect`, `implementer`, `critic`, `qa`, `security`, `devops`) with explicit handoffs.
- **Plan-to-ship lifecycle.** Six commands cover the path in Claude Code: `/spec`, `/plan`, `/build`, `/test`, `/review`, `/ship`. After a marketplace install, type them with the plugin prefix, such as `/project-toolkit:spec`. See [Call agents and skills](docs/call-agents-and-skills.md).
- **Review gates that loop back.** The critic returns APPROVED, APPROVED_WITH_CONCERNS, NEEDS_REVISION, or BLOCKED. NEEDS_REVISION sends the plan back to the agent that produced it. A QA failure sends the work back to the implementer.
- **One marketplace URL, two CLIs.** The same repository URL installs as a plugin marketplace in Claude Code and in GitHub Copilot CLI.
- **VS Code Copilot Chat agents.** Agent files for VS Code Copilot Chat ship in `.github/agents/`. No CI job loads them there (see [Host tiers](#host-tiers)).
- **Apache 2.0 licensed.**

## Is AI Agents right for you?

**Good fit:**

- You want governed plan, build, review, and ship stages in Claude Code or GitHub Copilot CLI.
- You want a critic, QA, and security agent to check work before it merges.
- Your team uses both Claude Code and Copilot CLI and wants one toolkit for both.

**Not a fit:**

- You only want a single-agent assistant. Claude Code or Copilot CLI alone covers that.
- You need Gemini CLI. This README covers Claude Code, GitHub Copilot CLI, and VS Code Copilot Chat; Codex, Cursor, Grok Build, Pi, Hermes, and Muse have install routes in [docs/installation.md](docs/installation.md#other-hosts). [Host tiers](#host-tiers) says which hosts CI checks.
- You want a tmux-driven pipeline across many CLIs. [AgentMux](https://github.com/markuswondrak/AgentMux) is an option there.

More answers: [FAQ](docs/faq.md). Copilot CLI install: [docs/installation.md](docs/installation.md#github-copilot-cli). Which lifecycle phases fit which task: [docs/when-to-use.md](docs/when-to-use.md). Every agent: [docs/agents/README.md](docs/agents/README.md). Every skill: [docs/skills/README.md](docs/skills/README.md).

---

## Fastest Start

Each AI tool has its own native marketplace flow. This repo ships a Claude Code marketplace at `.claude-plugin/marketplace.json` and a Copilot CLI marketplace at `.github/plugin/marketplace.json`, so the same repository URL works in both CLIs. Pick yours and paste the command(s) inside the CLI session.

**Claude Code.** Two steps: register the marketplace, then install the toolkit. Restart Claude Code when it finishes.

```text
/plugin marketplace add rjmurillo/ai-agents
/plugin install project-toolkit@ai-agents
```

**GitHub Copilot CLI.** The same two steps. No restart needed afterward; Copilot CLI picks agents up automatically.

```text
/plugin marketplace add rjmurillo/ai-agents
/plugin install project-toolkit@ai-agents
```

A Claude install lands the full set of agents and skills, including the six lifecycle skills. A Copilot install lands the same agents and skills generated from the same canonical sources, except the Claude-only `merge-resolver` skill (the `merge-resolver` agent ships to both). See [Verify Installation](#verify-installation) for the per-tool check that confirms your install, or [Alternative: Full Installation](#alternative-full-installation) for bundle details and platform paths.

> **Two non-blocking Claude Code hooks.** In Claude Code, the `project-toolkit@ai-agents` plugin registers two non-blocking hooks:
>
> 1. An advisory `Stop` hook (ADR-084 rule 2a) that prints a one-line `/reflect` or `/retrospective` suggestion when a session shows corrections, preferences, or repeated friction. It never blocks, never writes inside a repository, and keeps per-session markers under `$XDG_STATE_HOME/ai-agents-reflect-nudge` (default `~/.local/state/...`; `%LOCALAPPDATA%` on Windows). Set `AI_AGENTS_RETRO_NUDGE_THRESHOLD=0` (or `off`) to turn it off. It looks for `python3`, then `python`.
> 2. A fail-open `UserPromptSubmit` hook (ADR-109 2026-11-20 amendment) that injects up to three matching Serena memories from `.serena/memories/` on each prompt (producing no output when `.serena/memories/` is absent). It never blocks or erases a prompt (exits 0 on every failure path). Set `AI_AGENTS_MEMORY_RECALL=0` (or `off` or `false`) to turn it off. It filters `PATH` to exclude the project directory and checks `python3`, `python3.exe`, `python`, `python.exe`.
>
> The Copilot CLI plugin registers no hooks. Neither CLI gets tool-use hooks (ADR-097). Both hooks and some skills run Python scripts, so they need Python 3.10 or later on PATH (skills also accept `py` on Windows). Skill and hook scripts are held to a 3.10 syntax floor (`.claude/skills/build/references/rule-python.md`). Python 3.14.x is a contributor requirement for this repository (see [CONTRIBUTING.md](CONTRIBUTING.md#prerequisites)).

### Trust Boundary

- **Runs in:** Claude Code, GitHub Copilot CLI, or VS Code Copilot Chat. This repository ships agents, skills (some with Python scripts), rules/instructions, hooks, and marketplace metadata.
- **Hooks and local code:** Claude Code registers two non-blocking hooks: an advisory `Stop` hook (ADR-084 rule 2a) and a fail-open `UserPromptSubmit` memory-recall hook (ADR-109 2026-11-20 amendment). Copilot CLI registers no hooks. Neither registers tool-use hooks (ADR-097). The hooks and some skills run Python scripts, so they need Python 3.10+ on PATH (see the note above).
- **Data sent:** prompts, source context, and agent output go through the host CLI and its model. This repository runs no hosted service. Skills you invoke can reach other services: the `github` skill calls the GitHub API through `gh`, `research` can use the host's web search and fetch tools, `benchmark-models` sends your prompt to the `claude`, `codex`, and `gemini` CLIs you have installed and signed in to (plus the Anthropic API if you enable its `--judge` option with `ANTHROPIC_API_KEY`), `llm-council` routes prompts to `claude`, `codex`, `copilot`, or GitHub Models (`models.github.ai` via `gh auth token`), and `sol-loop` sends review briefs to a GPT Sol model via T3 delegation (on the `codex` provider), a host-native Sol subagent, or the fallback `codex` / `droid` CLI (read-only). The plugin registers no MCP servers; any MCP server you add (for example GitHub MCP or Serena) receives the data its tools are called with.
- **Permissions:** the host CLI's permission prompts apply. Review shell and git actions before you accept them. Child CLIs that a skill starts follow their own settings: `benchmark-models` runs `gemini` with `--yolo` (auto-approve, not sandboxed) in a throwaway workdir.
- **Remove access:** run `/plugin uninstall project-toolkit@ai-agents` in either CLI. See [Uninstallation](docs/installation.md#uninstallation).

### What You Get

| Component | Claude Code | Copilot CLI |
|-----------|-------------|-------------|
| Agents | Included | Included |
| Skills | Included | Included (all except Claude-only `merge-resolver` skill) |
| Lifecycle skills (`/spec` to `/ship`) | Included, run as slash commands (`/project-toolkit:spec` after a marketplace install) | Included, name the skill with a slash in your prompt (for example `Use /plan ...`), per GitHub's Copilot CLI skills docs |
| Hooks | Two non-blocking hooks: advisory `Stop` (ADR-084 rule 2a) and fail-open `UserPromptSubmit` memory recall (ADR-109 amendment) | Not registered |
| Session protocol | Included | Included |
| Review gates | Included | Included |

Specialized agent roles include analyst, architect, implementer, QA, security, devops, and more. See the [Agent Catalog](#agent-catalog) for the full list.

### Troubleshooting

- **Copilot CLI install fails with "No plugin.json found in repository":** This repo is a marketplace, not a single plugin. Run `/plugin marketplace add rjmurillo/ai-agents` first, then `/plugin install project-toolkit@ai-agents`.
- **`Denied by preToolUse hook from "project-toolkit@ai-agents"`:** Current plugin versions register no tool-use hooks (ADR-097), so this message cannot come from them. If you see it, your installed plugin predates that change. Reinstall with `/plugin install project-toolkit@ai-agents`.
- **`/plugin` not recognized, or plugin install fails or hangs:** Update your CLI to a recent stable release with plugin marketplace support, then retry. Check the version in a regular terminal with `claude --version` or `copilot --version`.
- **Agents not responding after install:** Restart Claude Code (Copilot CLI does not need a restart). Then verify with `Task(subagent_type="analyst", prompt="Hello, are you available?")` in Claude Code, `copilot plugin list` in Copilot CLI to confirm `project-toolkit@ai-agents` is installed, or `@orchestrator Hello, are you available?` in VS Code Copilot Chat.

---

## Where to Start

| I want to... | Go to |
|--------------|-------|
| **Use the agents right now** | [Fastest Start](#fastest-start) (above) |
| **Understand how it works** | [Key Concepts](#key-concepts) |
| **Contribute or modify agents** | [Developer Setup](#developer-setup) |
| **See all available agents** | [Agent Catalog](#agent-catalog) |
| **Full installation options** | [Alternative: Full Installation](#alternative-full-installation) |

---

## Table of Contents

- [AI Agents: Multi-Agent Toolkit for Claude Code and GitHub Copilot CLI](#ai-agents-multi-agent-toolkit-for-claude-code-and-github-copilot-cli)
  - [Why AI Agents](#why-ai-agents)
  - [Is AI Agents right for you?](#is-ai-agents-right-for-you)
  - [Fastest Start](#fastest-start)
    - [Trust Boundary](#trust-boundary)
    - [What You Get](#what-you-get)
    - [Troubleshooting](#troubleshooting)
  - [Where to Start](#where-to-start)
  - [Table of Contents](#table-of-contents)
  - [Purpose and Scope](#purpose-and-scope)
    - [What is AI Agents?](#what-is-ai-agents)
    - [Core Capabilities](#core-capabilities)
    - [Key Concepts](#key-concepts)
  - [Alternative: Full Installation](#alternative-full-installation)
    - [Quick Install (CLI marketplace)](#quick-install-cli-marketplace)
    - [Verify Installation](#verify-installation)
    - [Supported Platforms](#supported-platforms)
    - [Host tiers](#host-tiers)
  - [Quick Start](#quick-start)
    - [Examples](#examples)
      - [Simple Scenarios](#simple-scenarios)
      - [Advanced Scenarios](#advanced-scenarios)
  - [Lifecycle Skills](#lifecycle-skills)
  - [System Architecture](#system-architecture)
    - [How Agents Work Together](#how-agents-work-together)
    - [Agent Catalog](#agent-catalog)
    - [Directory Structure](#directory-structure)
  - [Additional Troubleshooting](#additional-troubleshooting)
  - [Contributing](#contributing)
    - [Developer Setup](#developer-setup)
    - [Agent Development](#agent-development)
  - [Documentation](#documentation)
  - [License](#license)

---

## Purpose and Scope

### What is AI Agents?

AI Agents is a coordinated multi-agent system for software development. It provides specialized AI agents that handle different phases of the development lifecycle, from research and planning through implementation and quality assurance.

The orchestrator is the hub of operations. Its logic spans the full range, from taking a "vibe" or a "shower thought" and building out a functional spec with acceptance criteria and user stories, to taking a well-defined idea as input and executing on it. Both bundles ship a roster of agents that cover the roles of software development, from vision and strategy, to architecture, implementation, and verification. Each role looks at something specific, like the critic that just looks to poke holes in other agents' (or your own) work, or DevOps that's concerned about how you deploy and operate the thing you just built.

The agents themselves use the platform specific handoffs to invoke subagents, keeping the orchestrator context clean. A great example of this is orchestrator facilitating creating and debating an [Architectural Decision Record](https://adr.github.io/) from research and drafting, to discussion, iterating on the issues, tie breaking when agents don't agree. And then extracting persistent knowledge to steer future agents to adhere. Artifacts are stored in your memory system if you have one enabled, and Markdown files for easy reference to both agents and humans.

### Core Capabilities

- **Specialized agents** for different development phases (analysis, architecture, implementation, QA, etc.)
- **Explicit handoff protocols** between agents with clear accountability
- **Multi-Agent Impact Analysis Framework** for comprehensive planning
- **Cross-session memory** with citation verification, graph traversal, and health reporting via Serena
- **Self-improvement system** with skill tracking and retrospectives
- **Quality gates** with pre-PR validation, session protocol enforcement, and automated CI checks
- **Reusable skills** for common development workflows (git, PR management, testing, linting)
- **Two-step plugin install** through the `/plugin marketplace add` and `/plugin install` flow, identical in Claude Code and Copilot CLI
- **CI/CD safeguards** with CodeQL, deterministic validators, and spec validation

### Key Concepts

| Term | Definition |
|------|------------|
| **Agent** | A specialized AI persona with a defined role (analyst, implementer, security, etc.) |
| **Orchestrator** | The coordinating agent that routes tasks to specialists and synthesizes results |
| **Handoff** | Explicit transfer of context and control between agents with clear accountability |
| **Skill** | A reusable workflow component for common tasks (git, PR, testing, linting, and more) |
| **Memory** | Cross-session context persistence via Serena for knowledge retention |
| **ADR** | Architectural Decision Record, structured documents capturing design decisions |
| **Quality Gate** | Validation checkpoint (critic review, QA pass, security scan) before proceeding |

---

## Alternative: Full Installation

The [Fastest Start](#fastest-start) above is the recommended path. Both CLIs ship a single `project-toolkit` plugin bundle; use the reference below for bundle sources, verification commands, and platform paths.

> See [CONTRIBUTING.md](CONTRIBUTING.md#prerequisites) for development setup including Python 3.14.x, pre-commit hooks, and test dependencies. In Claude Code, the `project-toolkit@ai-agents` plugin registers two non-blocking hooks: an advisory `Stop` hook (ADR-084 rule 2a) and a fail-open `UserPromptSubmit` memory-recall hook (ADR-109 2026-11-20 amendment), and no tool-use hooks (ADR-097). The hooks and skills that run Python scripts need Python 3.10 or later on PATH.

### Quick Install (CLI marketplace)

Register the marketplace once in the CLI you are using, then install `project-toolkit@ai-agents`. Claude Code resolves that repository to `.claude-plugin/marketplace.json`; Copilot CLI resolves it to `.github/plugin/marketplace.json`.

**Claude Code:**

```text
/plugin marketplace add rjmurillo/ai-agents
```

| Component | Install Command | What You Get |
|-----------|----------------|--------------|
| Project toolkit | `/plugin install project-toolkit@ai-agents` | Agents, reusable skills, and two non-blocking hooks from `src/claude/`. Claude Code plugins load no rule files, so most shipped skills carry the always-on rules (ADR-130 lists the 19 deferred skills) |

**GitHub Copilot CLI:**

```text
/plugin marketplace add rjmurillo/ai-agents
```

| Component | Install Command | What You Get |
|-----------|----------------|--------------|
| Copilot full toolkit | `/plugin install project-toolkit@ai-agents` | Agents, skills, and instructions from `src/copilot-cli/` (Copilot CLI) |

Claude Code installs ship a single `project-toolkit` plugin from `src/claude/` (the separate agents-only `claude-agents` bundle was retired; ADR-109). Copilot CLI installs ship a single `project-toolkit` plugin from `src/copilot-cli/` because `src/copilot-cli/.claude-plugin/plugin.json` declares one identity; an agents-only Copilot install would silently register as `project-toolkit` and is therefore not advertised (issue #1840).

### Verify Installation

After installing, confirm the agents are loaded.

**Claude Code:**

```text
Task(subagent_type="analyst", prompt="Hello, are you available?")
```

**GitHub Copilot CLI:**

```bash
copilot plugin list
```

The output should include `project-toolkit@ai-agents`. To exercise an agent end-to-end, run `copilot -p "analyst: respond with 'available'"`.

**VS Code (Copilot Chat):**

```text
@orchestrator Hello, are you available?
```

### Supported Platforms

| Platform | Agent Location | Usage |
|----------|---------------|-------|
| **Claude Code CLI** | `src/claude/` | Use `Task(subagent_type="...")` |
| **GitHub Copilot CLI** | `src/copilot-cli/` | Use `--agent` flag, `/agent` to select, or call out agent by name |
| **VS Code / GitHub Copilot** | `.github/agents/` | Use `@agent` syntax in Copilot Chat |

### Host tiers

A tier says how much proof CI gives for a host. [Install the toolkit on your host](docs/training/install-on-every-host.md#host-tiers) defines the tiers, says what each job checks, and gives the measured skill and agent numbers. It also says how to tell a job that ran and passed from a job that did not run.

| Host | Tier | CI job |
|------|------|--------|
| Claude Code | Verified | `smoke-claude-plugin`, `smoke-claude-hooks` |
| GitHub Copilot CLI | Reduced surface | `smoke-copilot` |
| Codex | Reduced surface | `smoke-codex` |
| Grok Build | Verified | `smoke-grok` |
| Pi | Reduced surface | `smoke-pi` |
| Hermes | Reduced surface | `smoke-hermes` |
| VS Code and Visual Studio | Experimental | None |
| Cursor | Experimental | None |
| Muse personal agent | Experimental | None |
| Muse Code | Experimental | None |

Install routes for the hosts that this README does not cover are in [docs/installation.md](docs/installation.md#other-hosts). See [docs/installation.md](docs/installation.md) for full installation documentation, including platform-specific paths, troubleshooting, and post-installation steps.

---

## Quick Start

After installing the agents with the method of your choice, you can either select one of them explicitly, ask your LLM to use the agent by name, or even prefix your input with the name of the agent.

### Examples

Here are prompts you can copy and paste. Prefix with the agent name to route directly, or use the orchestrator for multi-step workflows.

#### Simple Scenarios

Review code quality:

> critic: review @src/auth/login-handler.ts for coupling, error handling gaps, and test coverage. Deliver a verdict (APPROVED, APPROVED_WITH_CONCERNS, NEEDS_REVISION, or BLOCKED) with specific line references.

Shows the critic agent doing a focused code review.

Investigate a bug:

> analyst: the /api/users endpoint returns 500 when the email contains a plus sign. Trace the request through the handler, identify the root cause, and propose a fix.

Shows the analyst doing root cause analysis on a specific bug.

Scan for vulnerabilities:

> security: scan @src/api/ for OWASP Top 10 vulnerabilities. Focus on injection, broken auth, and data exposure. Output a threat matrix with CWE identifiers and severity ratings.

Shows the security agent doing a targeted scan.

Write tests for existing code:

> qa: write pytest tests for @scripts/validate_session_json.py. Cover happy path, malformed input, missing required fields, and boundary conditions. Target 95% line coverage.

Shows the QA agent generating tests with specific coverage targets.

Document a module:

> /technical-writing document @scripts/memory_enhancement/ as a user guide. Include purpose, installation, CLI usage with examples, and architecture overview. Write for developers who have never seen this codebase.

Shows the `technical-writing` skill creating developer documentation.

Plan a feature:

> /plan break down "add webhook retry with exponential backoff" into milestones. Include acceptance criteria, estimated complexity, dependencies, and a suggested implementation order.

Shows the `plan` skill creating structured work packages.

#### Advanced Scenarios

End-to-end feature pipeline:

> orchestrator: build the webhook retry system described in @.project-toolkit/specs/webhook-retry.md. Start with analyst to verify requirements. Then the plan skill to create work packages. Run critic to stress-test the plan. Then implementer to write code and tests. Run qa to verify coverage meets acceptance criteria. Run security to scan for injection and replay risks. Fix all critical findings recursively until critic, qa, and security pass. Open a PR.

The orchestrator chains five agents and the `plan` skill into a full development pipeline with quality gates at each stage.

Architecture review:

> orchestrator: conduct a full review of @docs/architecture/service-mesh.md. Route through analyst for data accuracy, architect for structural decisions, security for threat modeling with CWE/CVSS ratings, critic to stress-test for gaps, and independent-thinker to challenge assumptions. Synthesize all findings into a single summary highlighting consensus and disagreements.

Five agents examine the same artifact through different lenses. The orchestrator synthesizes their independent assessments.

Debug, fix, and ship:

> orchestrator: the payment webhook handler drops events when Redis is unavailable. Have analyst investigate the failure pattern in the logs. Then architect propose a resilient design with fallback queuing. Then implementer build the fix with tests. Run qa and security to validate. Open a PR when all checks pass.

Turns an incident report into a shipped fix through structured agent collaboration.

Technology migration evaluation:

> orchestrator: we are considering migrating from REST to gRPC for internal services. Route through analyst to research benchmarks and ecosystem maturity. Then architect to map impact on existing contracts. Then security to threat-model the new transport layer. Then devops to estimate CI/CD changes. Then independent-thinker to argue the strongest case for staying with REST. Then high-level-advisor to deliver a CONTINUE, PIVOT, or CUT verdict with conditions.

Six agents build a decision package. Each contributes a different dimension of analysis. The advisor synthesizes everything into an actionable verdict.

Strategic prioritization:

> orchestrator: we have three candidate features for next quarter: plugin marketplace, offline mode, and admin audit logging. For each, run analyst for effort and risk, roadmap to score with RICE and KANO, security for compliance implications, and devops for operational burden. Then independent-thinker to argue which one we will most regret skipping. Then high-level-advisor to rank all three with a clear recommendation.

The orchestrator runs the same evaluation pipeline across all candidates, producing comparable data for a defensible quarterly plan.

---

## Lifecycle Skills

Six lifecycle skills that map to the development lifecycle. Claude Code runs them as slash commands. Each one activates the right agents and quality gates automatically.

```text
  DEFINE          PLAN           BUILD          VERIFY         REVIEW          SHIP
 ┌──────┐      ┌──────┐      ┌──────┐      ┌──────┐      ┌──────┐      ┌──────┐
 │ Idea │ ───> │ Spec │ ───> │ Code │ ───> │ Test │ ───> │  QA  │ ───> │  Go  │
 │Refine│      │  PRD │      │ Impl │      │Debug │      │ Gate │      │ Live │
 └──────┘      └──────┘      └──────┘      └──────┘      └──────┘      └──────┘
  /spec          /plan          /build        /test         /review       /ship
```

| What you're doing | Command | What happens |
|-------------------|---------|--------------|
| Define what to build | `/spec` | First-principles and memory-first gates, CVA analysis, testable acceptance criteria, critic review |
| Plan how to build it | `/plan` | Milestones, atomic tasks (S/M/L), dependency graph, risk register |
| Build incrementally | `/build` | TDD slices, atomic commits, four mandatory exit gates (code quality, taste lints, doc accuracy, orphan refs) |
| Prove it works | `/test` | 6 quality gates (functional, non-functional, security, DevOps, DX, observability) |
| Review before merge | `/review` | Spec-compliance gate, then review axes picked by risk |
| Ship to production | `/ship` | Pre-flight checks, PR creation, ship report |

Each command chains to the next. Output from `/spec` feeds into `/plan`, which feeds into `/build`, and so on. You can also jump in at any point for smaller tasks.

**Standard feature:**

```text
/spec Add OAuth2 login flow with JWT tokens
/plan
/build
/test
/review
/ship
```

**Quick fix:**

```text
/build Fix null reference in UserService.GetById
/test
/ship
```

See [docs/workflow-commands.md](docs/workflow-commands.md) for the full command reference.

---

## System Architecture

### How Agents Work Together

The orchestrator coordinates specialized agents through explicit handoffs. Each agent focuses on its domain, and the orchestrator synthesizes results.

```mermaid
flowchart LR
    User([User]) --> Orchestrator
    
    subgraph Planning
        Orchestrator --> Analyst
        Orchestrator --> Architect
        Orchestrator --> Planner[Milestone Planner]
    end
    
    subgraph Implementation
        Orchestrator --> Implementer
        Implementer --> Code[Code + Tests]
    end
    
    subgraph Quality
        Orchestrator --> QA
        Orchestrator --> Security
        Orchestrator --> Critic
    end
    
    Code --> QA
    QA --> |pass| Done([Done])
    QA --> |fail| Implementer
    Critic --> |APPROVED| Implementer
    Critic --> |NEEDS_REVISION| Planner
```

**Typical flow:**

1. **User** describes a task to the **Orchestrator**
2. **Orchestrator** routes to **Analyst** for research and feasibility
3. **Architect** designs the solution; **Milestone Planner** breaks it into work packages
4. **Implementer** writes code and tests
5. **QA** and **Security** validate; **Critic** stress-tests the approach
6. On approval, work is complete; on failure, it loops back for fixes

### Agent Catalog

Both bundles include every agent. Spec generation is part of the `spec` skill (issue #2001), available in both bundles. Both bundles share the same templates.

| Agent | Purpose | Output | Bundle |
|-------|---------|--------|--------|
| **orchestrator** | Task coordination and routing | Delegated results from specialists | both |
| **analyst** | Research, feasibility analysis, trade-off evaluation | Quantitative findings with evidence | both |
| **architect** | System design evaluation, ADRs, pattern enforcement | ADRs (MADR 4.0), design reviews (APPROVED / NEEDS_CHANGES / NEEDS_ADR / BLOCKED / REJECTED) | both |
| **code-reviewer** | Code review for correctness, conventions, and duplicated logic | Findings with file and line evidence | both |
| **code-simplifier** | Simplify recently changed code while preserving behavior | Rewrite diff or focused refactors | both |
| **comment-analyzer** | Check code comments for accuracy, completeness, and maintainability | Specific corrections with evidence | both |
| **implementer** | Production code and tests | Code, tests, commits | both |
| **critic** | Plan stress-testing, gap identification | Verdicts: APPROVED / APPROVED_WITH_CONCERNS / NEEDS_REVISION / BLOCKED | both |
| **qa** | Test strategy and verification | Test reports, coverage analysis | both |
| **security** | Threat modeling, vulnerability assessment | Threat matrices with CWE/CVSS ratings | both |
| **silent-failure-hunter** | Audit error handling and fallback behavior for silent failures | Evidence-backed findings and remediation | both |
| **devops** | CI/CD pipelines, operational planning | Infrastructure configs, maintenance estimates | both |
| **roadmap** | Strategic prioritization, RICE/KANO analysis | Priority stacks, cost-benefit analysis | both |
| **retrospective** | Learning extraction | Actionable insights, skill updates | both |
| **failure-analyst** | Root causes across 20 to 25 sampled failed runs | One proposed edit to factory code, with log evidence | both |
| **failure-mode-judge** | Fixed failure modes scored across 20 to 25 sampled runs per group | Per-mode rates and cross-group patterns, no edits | both |
| **high-level-advisor** | Strategic decisions, unblocking | Direct verdicts (DO / DON'T), Priority Stacks (P0-P2 / KILL), CONTINUE / PIVOT / CUT | both |
| **independent-thinker** | Challenge assumptions, devil's advocate | Counter-arguments with alternatives | both |
| **pr-test-analyzer** | Assess behavioral test coverage in pull requests | Ranked coverage gaps and recommendation | both |
| **merge-resolver** | Resolve git/PR merge conflicts | Pattern-based resolution plan | both |
| **type-design-analyzer** | Evaluate type designs for invariants, encapsulation, and usefulness | Qualitative analysis and design ratings | both |

See [AGENTS.md](AGENTS.md) for detailed agent documentation.

### Directory Structure

```text
ai-agents/
├── src/
│   ├── vs-code-agents/      # VS Code / GitHub Copilot agents
│   ├── copilot-cli/         # GitHub Copilot CLI plugin (agents, skills, instructions)
│   └── claude/              # Claude Code CLI plugin (agents, skills, rules, hooks)
├── templates/               # Canonical templates (agents, skills, rules, hooks, platforms)
├── build/                   # Generators and build orchestration (build/scripts/build_all.py)
├── scripts/                 # Validation and utility scripts
├── docs/                    # Documentation
├── .agents/                 # Governance, steering, schemas, and guides
├── .project-toolkit/        # Project artifacts (ADRs, specs, plans, retrospectives)
├── .claude-plugin/          # Claude Code marketplace manifest
├── .github/plugin/          # GitHub Copilot CLI marketplace manifest
├── .github/copilot-instructions.md  # GitHub Copilot instructions
└── AGENTS.md                        # Agent instructions (Claude Code reads it)
```

---

## Additional Troubleshooting

<details>
<summary><strong>Agent not responding or not found</strong></summary>

- **Restart your editor** after installation to reload agent definitions
- Verify installation with the [Verify Installation](#verify-installation) commands
- Check that you're using the correct syntax for your platform (`Task()` for Claude, `@agent` for VS Code)

</details>

<details>
<summary><strong>/plugin command not recognized</strong></summary>

- Update Claude Code or Copilot CLI to a build with plugin marketplace support, then run the two-step flow:
  1. `/plugin marketplace add rjmurillo/ai-agents`
  2. `/plugin install project-toolkit@ai-agents`
- Ensure you're running inside Claude Code CLI or Copilot CLI, not a regular shell. The command is built into the AI tool.

</details>

<details>
<summary><strong>Python version errors when running tests</strong></summary>

- This project requires **Python 3.14.x** for development (running tests, linters, build scripts). In Claude Code, the `project-toolkit@ai-agents` plugin registers two non-blocking hooks: an advisory `Stop` hook (ADR-084 rule 2a) and a fail-open `UserPromptSubmit` memory-recall hook (ADR-109 2026-11-20 amendment), and no tool-use hooks (ADR-097). The hooks and skills that run Python scripts need Python 3.10 or later on PATH.
- The `.python-version` file pins the exact version (currently 3.14.8)
- See [CONTRIBUTING.md](CONTRIBUTING.md#prerequisites) for detailed setup

</details>

<details>
<summary><strong>Orchestrator not routing to agents correctly</strong></summary>

- Be explicit: prefix prompts with the agent name (e.g., `analyst: ...`)
- Check that agents were installed for your specific platform
- Review [Quick Start examples](#examples) for correct syntax

</details>

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for detailed contribution guidelines.

### Developer Setup

If you're contributing code or running tests locally:

**Dev container option:** open the repository in a dev container (VS Code "Reopen in Container", or `devcontainer up`). It installs Python 3.14, uv, Node 26, PowerShell 7.5, and the GitHub CLI, runs `uv sync --frozen --extra dev`, and installs the Git hooks. That covers most of step 2; run the remaining `git config blame.ignoreRevsFile` command and the smoke test yourself. Steps 1, 3, 4, and 5 stay manual. Open a normal clone, not a git worktree: a worktree's `.git` file points outside the container mount, so the Lefthook install exits 128. Each feature reference carries a sha256 digest, so integrity is verified without an extra flag; add `--frozen-lockfile` to also check `devcontainer-lock.json`.

1. Fork and clone the repository
2. From the clone root, run one command to install dependencies and Git hooks
   and to prove the setup with a quick test:

   ```bash
   uv sync --frozen --extra dev && uv run --frozen lefthook install --reset-hooks-path && uv run --frozen lefthook check-install && git config blame.ignoreRevsFile .git-blame-ignore-revs && uv run --frozen pytest tests/test_workspace_limits.py -q
   ```

   It needs Python 3.14 and [UV](https://docs.astral.sh/uv/getting-started/installation/).
   Run the full suite later with `uv run --frozen pytest tests/`.

3. Set up environment variables (copy `.env.example` to `.env` and fill in your API keys)
4. Make changes following the guidelines
5. Submit a pull request

### Agent Development

This project uses a **template-based generation system**. To modify agents:

1. Edit templates in `templates/agents/` (`*.shared.md`, plus `*.claude.md.tmpl` and `*.copilot.md.tmpl` where platform-specific)
2. Run `uv run python build/scripts/build_all.py` to compile platform templates and regenerate all agent trees and `docs/agent-catalog.md`
3. Commit both template and generated files

**Do not edit generated agent files in `src/claude/agents/`, `.claude/agents/`, `src/copilot-cli/agents/`, `.github/agents/`, or `src/vs-code-agents/` directly.** See [.agents/governance/GENERATOR-FILES.md](.agents/governance/GENERATOR-FILES.md) and [CONTRIBUTING.md](CONTRIBUTING.md) for details.

---

## Documentation

| Document | Description |
|----------|-------------|
| [docs/getting-started.md](docs/getting-started.md) | Step-by-step setup guide |
| [docs/faq.md](docs/faq.md) | Short answers on install, platforms, agent count, review gates, and requirements |
| [docs/agents/README.md](docs/agents/README.md) | One page per agent: when to use it, a prompt to copy, and what you get back |
| [docs/skills/README.md](docs/skills/README.md) | One page per skill: when to use it, what to type, outputs, and scripts |
| [docs/agents-and-skills.md](docs/agents-and-skills.md) | How agents and skills differ and work together |
| [docs/call-agents-and-skills.md](docs/call-agents-and-skills.md) | The exact syntax to call an agent or skill on each host |
| [docs/agent-catalog.md](docs/agent-catalog.md) | Generated table of every agent template, with role and size |
| [docs/architecture.md](docs/architecture.md) | Plugin structure, template system, design decisions |
| [docs/customization.md](docs/customization.md) | How to extend and customize agents, skills, and hooks |
| [docs/installation.md](docs/installation.md) | Complete installation guide |
| [docs/project-structure.md](docs/project-structure.md) | Annotated repo layout (what to edit vs generated) |
| [AGENTS.md](AGENTS.md) | Comprehensive usage guide |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contribution guidelines and agent development |
| [copilot-instructions.md](.github/copilot-instructions.md) | GitHub Copilot integration |
| [docs/workflow-commands.md](docs/workflow-commands.md) | Lifecycle commands (/spec, /plan, /build, /test, /review, /ship) |
| [docs/when-to-use.md](docs/when-to-use.md) | Fitness guide: which lifecycle phases fit which task shapes, and when the full lifecycle is overkill |
| [docs/ideation-workflow.md](docs/ideation-workflow.md) | Ideation workflow documentation |
| [docs/markdown-linting.md](docs/markdown-linting.md) | Markdown standards |
| [docs/runbooks/README.md](docs/runbooks/README.md) | Operational runbooks: red CI on main, publish failures, drift alerts, rollback, leaked secrets, hook failures |
| [docs/agent-readiness.md](docs/agent-readiness.md) | Agent Readiness signals: which pass, which are out of scope, and why |

---

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
