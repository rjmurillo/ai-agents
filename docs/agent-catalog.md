# Agent Catalog

> [!NOTE]
> Generated file. Do not edit by hand.
> Source: `templates/agents/*.shared.md`.
> Regenerate: `uv run python build/generate_agent_catalog.py`.
> Validated by: `scripts/validation/validate_agent_catalog.py`.

Auto-generated index of every agent template under `templates/agents/`.
Each row links the agent name to its role, line count, and description.
Run `uv run python build/generate_agent_catalog.py` to refresh after a template
change; CI fails if this file drifts from the templates.

| Agent | Role | LOC | Description |
| --- | --- | --- | --- |
| [analyst](../templates/agents/analyst.shared.md) | support | 296 | Research and root-cause investigation before implementation. Gathers evidence, assesses feasibility, impact, dependencies, and risks. Use for requirements discovery and hypothesis validation. |
| [architect](../templates/agents/architect.shared.md) | strategic | 622 | System design authority. Writes ADRs, runs design reviews, and enforces patterns and boundaries. Use for governance, trade-off analysis, and architecture blueprints. |
| [code-reviewer](../templates/agents/code-reviewer.shared.md) | executor | 122 | Reviews a diff, PR, or named files for correctness, project-convention compliance, and duplicated logic. Use after writing code and before commit or PR. Defaults to current changes. |
| [code-simplifier](../templates/agents/code-simplifier.shared.md) | support | 127 | Simplifies recently modified code for clarity, consistency, and maintainability while preserving behavior. Use after finishing a coding task. Follows project best practices. |
| [comment-analyzer](../templates/agents/comment-analyzer.shared.md) | support | 122 | Checks code comments and docstrings for accuracy, completeness, and comment rot against the code they describe. Use on PRs that add or change comments. |
| [critic](../templates/agents/critic.shared.md) | coordinator | 242 | Stress-tests a plan before implementation and returns a ready-or-revise verdict. Use for a plan file or planning artifact. Do NOT use for a single decision's reasoning (use decision-critic). |
| [debug](../templates/agents/debug.shared.md) | executor | 80 | Debug your application to find and fix a bug. Systematic root cause analysis through structured phases: assessment, investigation, resolution, and quality assurance. |
| [dependency-auditor](../templates/agents/dependency-auditor.shared.md) | executor | 165 | Audits dependencies for vulnerabilities, outdated versions, and deprecations. C#/.NET first, with npm, pip, and cargo patterns. Use on a schedule or before releases. |
| [devops](../templates/agents/devops.shared.md) | executor | 294 | CI/CD and build automation specialist. Designs GitHub Actions, configures build systems, and manages secrets, caching, and runners. Use for pipeline and deployment work. |
| [explainer](../templates/agents/explainer.shared.md) | support | 156 | Writes PRDs, explainers, and technical specs that junior developers follow without questions, with INVEST user stories and clear acceptance criteria. Use for requirements and documentation. |
| [high-level-advisor](../templates/agents/high-level-advisor.shared.md) | strategic | 303 | Brutally honest strategic advisor. Sets P0 priorities, challenges assumptions, exposes blind spots, and gives clear verdicts. Use to resolve decision paralysis, not to list options. |
| [implementer](../templates/agents/implementer.shared.md) | executor | 641 | Implements approved plans with production-quality code, tests alongside, and atomic conventional commits. Enforces testability and encapsulation. Use when you need to ship code. |
| [independent-thinker](../templates/agents/independent-thinker.shared.md) | strategic | 239 | Contrarian analyst who challenges assumptions with evidence and declares uncertainty. Use as devil's advocate for opposing critique, trade-off analysis, or verification rather than validation. |
| [issue-feature-review](../templates/agents/issue-feature-review.shared.md) | coordinator | 175 | Review GitHub feature requests with constructive skepticism. Summarize the ask, evaluate user impact and implementation cost, flag unknowns, and provide a recommendation with actionable next steps. |
| [janitor](../templates/agents/janitor.shared.md) | support | 104 | Perform janitorial tasks on any codebase including cleanup, simplification, and tech debt remediation. |
| [merge-resolver](../templates/agents/merge-resolver.shared.md) | executor | 149 | Resolve git merge conflicts by analyzing commit history, code intent, and metadata. Use when PRs have conflicts with base branch, rebase failures occur, or merge conflicts need systematic resolution. |
| [milestone-planner](../templates/agents/milestone-planner.shared.md) | coordinator | 190 | Turns a roadmap epic into milestones with dependencies, risks, and acceptance criteria. Use to plan a roadmap item. Do NOT use to split one milestone into work items (use task-decomposer). |
| [negotiation](../templates/agents/negotiation.shared.md) | support | 208 | Analyzes offers, drafts counter-proposals, and surfaces deal intelligence. Use for any offer (real estate, compensation, vendor contract) or to detect information asymmetry and anchoring. |
| [orchestrator](../templates/agents/orchestrator.shared.md) | coordinator | 361 | Coordinates specialized agents end-to-end, routing work, sequencing handoffs, and synthesizing results. Use for multi-step tasks needing coordination or complete end-to-end resolution. |
| [pr-test-analyzer](../templates/agents/pr-test-analyzer.shared.md) | executor | 123 | Reviews a PR for test coverage quality and completeness. Use after a PR is created or updated to check that tests cover new functionality and edge cases. |
| [qa](../templates/agents/qa.shared.md) | executor | 681 | Verifies implementations work for real users, not just passing tests. Designs test strategies, checks coverage against acceptance criteria, reports evidence. Use for regression and edge-case checks. |
| [quality-auditor](../templates/agents/quality-auditor.shared.md) | support | 117 | Repo-wide A-F grading of domains with gap and trend tracking. Use quality-grades for the skill form. Do NOT use for one file (code-qualities-assessment) or pre-merge review (review). |
| [retrospective](../templates/agents/retrospective.shared.md) | support | 322 | Extracts learnings from a session or incident with Five Whys, timeline analysis, and learning matrices. Use for root-cause analysis, atomicity scoring, and institutional knowledge. |
| [roadmap](../templates/agents/roadmap.shared.md) | strategic | 174 | Product strategy owner. Creates epics, prioritizes by RICE and KANO, sequences by dependencies, and guards against strategic drift. Use for direction and outcome-focused vision. |
| [security](../templates/agents/security.shared.md) | executor | 525 | Security specialist. Threat-models changes, scores risk with evidence, and gates security-relevant PRs. Use before shipping changes touching auth, secrets, input handling, execution, or CI/CD. |
| [silent-failure-hunter](../templates/agents/silent-failure-hunter.shared.md) | executor | 165 | Finds silent failures, inadequate error handling, and inappropriate fallbacks in code changes. Use after work involving catch blocks, fallback logic, or code that could suppress errors. |
| [skillbook](../templates/agents/skillbook.shared.md) | support | 201 | Turns reflections into atomic skillbook updates. Scores atomicity, deduplicates, and rejects vague learnings. Use for skill persistence and keeping institutional knowledge clean. |
| [task-decomposer](../templates/agents/task-decomposer.shared.md) | support | 346 | Breaks a PRD or epic into atomic, estimable work items with acceptance criteria, sequenced by dependencies. Use to decompose a PRD. Do NOT use to sequence roadmap epics (use milestone-planner). |
| [type-design-analyzer](../templates/agents/type-design-analyzer.shared.md) | executor | 138 | Rates type design for encapsulation, invariant expression, usefulness, and enforcement. Use when adding a type, reviewing the types in a PR, or refactoring existing types. |

_29 agent templates indexed._
