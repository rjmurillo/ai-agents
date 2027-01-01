# Skill Creation Criteria

## Purpose

Define when a problem warrants a dedicated skill versus direct LLM handling. Prevents both under-skilling (repeated protocol violations) and over-skilling (maintenance burden without benefit).

**Core principle** (from vexjoy): "Ask 'Should the LLM do this?' not 'Can it?'"

Skills with a template under `templates/skills/` are template-owned (ADR-108): edit `templates/skills/<name>.SKILL.md.tmpl`, not `SKILL.md`, and rerun `build/scripts/build_all.py`.

---

## The Solved/Unsolved Framework

### Solved Problems → Skill

Problems with **known, repeatable solutions** that benefit from deterministic execution:

| Characteristic | Example |
|----------------|---------|
| Has documented procedure | Git operations, PR creation |
| Failure mode is "skipped step" | Session protocol compliance |
| Outcome is verifiable | File existence, API response |
| Repeats frequently (>3x/week) | PR comment parsing |
| Error-prone when improvised | Markdown linting |

### Unsolved Problems → LLM Direct

Problems requiring **contextual judgment** where the "right answer" varies:

| Characteristic | Example |
|----------------|---------|
| Requires interpretation | "Is this code secure?" |
| Answer depends on context | Architecture decisions |
| Novel each time | Bug diagnosis |
| Benefits from debate | ADR review (multi-agent) |
| No single correct procedure | Code review feedback |

---

## Decision Matrix

Use this matrix to determine skill candidacy:

| Question | Yes → Skill | No → LLM |
|----------|-------------|----------|
| Is there a documented procedure? | Create skill | Handle directly |
| Do failures come from skipping steps? | Add phase gates | Trust LLM judgment |
| Is the output format fixed? | Skill standardizes | LLM adapts |
| Does it repeat >3x per week? | Skill amortizes cost | One-off handling |
| Can success be programmatically verified? | Skill enforces | LLM validates |

**Threshold**: If ≥3 answers are "Yes → Skill", create a skill.

---

## Skill Creation Checklist

Before creating a skill, verify:

### Required Justification

- [ ] **Frequency**: Problem occurs >3x per week
- [ ] **Failure pattern**: >2 incidents from same root cause
- [ ] **Procedure exists**: Can document step-by-step
- [ ] **Verification possible**: Can check success programmatically

### Anti-Patterns to Avoid

- [ ] NOT creating skill for one-time task
- [ ] NOT duplicating existing skill capability
- [ ] NOT wrapping simple tool invocation (use tool directly)
- [ ] NOT adding skill for subjective judgment tasks

### Design Requirements

- [ ] Clear entry criteria (when to invoke)
- [ ] Defined output format
- [ ] Phase gates for multi-step workflows (see [SKILL-PHASE-GATES.md](./SKILL-PHASE-GATES.md))
- [ ] Success metrics
- [ ] Frontmatter uses block-style YAML arrays (not inline `['tool1', 'tool2']`)

---

## Creating New Skills: Use SkillForge

**RECOMMENDED**: Use the `SkillForge` skill for all new skill creation.

```text
SkillForge: create a skill for [your goal]
```

### Why SkillForge

| Manual Creation | SkillForge |
|-----------------|--------------|
| Ad-hoc analysis | 11 thinking models systematically applied |
| Varies by author | Consistent quality via evolution scoring (≥7) |
| No peer review | Multi-agent synthesis panel (unanimous approval) |
| Missing edge cases | Regression questioning until exhausted |
| Scripts optional | Automation analysis for agentic operation |

### SkillForge Quality Gates

SkillForge enforces these automatically:

| Gate | Requirement |
|------|-------------|
| Timelessness score | ≥7/10 (future-proof design) |
| Panel approval | 3/3 or 4/4 unanimous (Design, Usability, Evolution, Script agents) |
| Frontmatter validation | Only allowed properties |
| Extension points | ≥2 documented |
| Fast-fail and independent check | Scripts fail fast; a separate check confirms the outcome where it can be checked independently |

Refs: #6688 replaced the old script-checks-itself gate in SkillForge; this row names the gate that replaced it.

### When to Use SkillForge

| Scenario | Approach |
|----------|----------|
| New production skill | **SkillForge** (full analysis) |
| Quick prototype | Manual creation, then SkillForge refinement |
| Skill modification | Direct edit (existing skills already validated) |
| Simple wrapper (<10 lines) | Manual creation acceptable |

### SkillForge Process Overview

```text
Your Goal → Phase 1: Deep Analysis (11 lenses, regression questions)
          → Phase 2: Specification (XML with WHY for all decisions)
          → Phase 3: Generation (SKILL.md, references/, scripts/)
          → Phase 4: Synthesis Panel (unanimous approval required)
          → Production-Ready Skill
```

### Integration with This Document

SkillForge uses these criteria internally:

- Solved/Unsolved Framework → Phase 1 requirement analysis
- Decision Matrix → Skill candidacy validation
- Complexity Tiers → Architecture pattern selection
- Phase Gates → Built into generated skills (Tier 2+)

**Reference**: [`.claude/skills/SkillForge/SKILL.md`](../../.claude/skills/SkillForge/SKILL.md)

---

## Examples

### Good Skill Candidates

| Problem | Why Skill? |
|---------|-----------|
| PR comment response | Fixed workflow: gather→triage→respond→verify |
| Session log creation | Repeats daily, fixed format, verifiable |
| Merge conflict resolution | Documented procedure, error-prone manual |
| Markdown fence fixing | Deterministic transformation |

### Bad Skill Candidates

| Problem | Why Not? |
|---------|----------|
| "Review this code" | Subjective, context-dependent |
| "Explain this error" | Novel each time, requires interpretation |
| "Design this feature" | No single correct procedure |
| "Is this approach good?" | Judgment call, benefits from debate |

### Borderline Cases

| Problem | Resolution |
|---------|------------|
| ADR review | **Hybrid**: Skill orchestrates debate, LLMs provide judgment |
| Security scan | **Skill with LLM gate**: Deterministic scan + LLM triage |
| Plan creation | **Multi-phase skill**: Structured workflow, LLM content |

---

## Skill Complexity Tiers

Match skill complexity to problem complexity:

### Tier 1: Simple Wrapper

- Single-step execution
- No phase gates needed
- Example: `fix-markdown-fences`

```markdown
---
name: fix-markdown-fences
description: Fix malformed markdown fence closings
---

# Fix Markdown Fences

Run: `npx markdownlint-cli2 --fix "**/*.md"`
```

### Tier 2: Multi-Step Workflow

- 2-4 phases
- Phase gates between major steps
- Example: `merge-resolver`

```markdown
---
name: merge-resolver
---

# Merge Resolver

## Phase 1: Gather Context
[Evidence gate]

## Phase 2: Analyze Conflicts
[Verification gate]

## Phase 3: Apply Resolution
```

### Tier 3: Orchestrated Pipeline

- Multiple agents/tools coordinated
- Review gates
- Example: `planner`

```markdown
---
name: planner
---

# Planner

## Planning Phase (N steps)
[Documentation gate]

## Review Phase (2 steps)
[Review gate: TW, QR]

## Execution Phase (7 steps)
[Multiple verification gates]
```

---

## Skill vs Agent Decision

Sometimes the question is "skill or agent?"

| Factor | Skill | Agent |
|--------|-------|-------|
| **Scope** | Single workflow | Domain expertise |
| **Invocation** | Direct (Skill tool) | Via Task tool |
| **Context** | Loads on demand | Full agent context |
| **Persistence** | Stateless | Can maintain state |
| **Token cost** | Low (skill-specific) | High (agent prompt) |

**Rule of thumb**:

- **Skill**: "Do this specific thing following this procedure"
- **Agent**: "Apply your expertise to this problem"

### Skill-first rule

Prefer a skill over a subagent dispatch when the work does not need an isolated context. A skill runs in the current context and loads on demand. A Task spawn starts a fresh context and loads the full agent prompt.

Choose an agent when the work needs isolation: independent review, bias-free investigation, or an adversarial second view. The agent-vs-skill discriminator (`scripts/validation/check_agent_skill_discriminator.py`) enforces this rule at the PR gate. The 4-criterion scoring and verdict rule are in `.project-toolkit/audits/2026-05-10-agent-skill-classification-audit.md`.

This section is the written authority for the rule. ADR-030 first proposed it as an amendment memo to ADR-027, and its status is now `rejected`. The rule does not depend on the latency figures in that memo.

---

## Skill vs Passive Context

Before creating a skill, determine if the content belongs as passive context in AGENTS.md instead. Passive context achieves higher compliance rates for knowledge-based tasks (Vercel research: 100% vs 79% for skills).

**Source**: [Vercel passive context research](../../.project-toolkit/analysis/vercel-passive-context-vs-skills-research.md)

### Decision Criteria

| Question | Yes = Passive Context | Yes = Skill |
|----------|----------------------|-------------|
| Is it knowledge the agent needs in every session? | Passive context | |
| Is it reference knowledge that only some tasks need? | | Skill (`user-invocable: false`) |
| Does it need tool access (file mutation, API calls)? | | Skill |
| Does it fail when the agent forgets to load it? | Passive context (eliminates decision point) | |
| Is it a vertical, multi-step workflow? | | Skill |
| Is the content outside model training data? | If every session needs it | If only some tasks need it |
| Is it user-triggered on demand? | | Skill |
| Does instruction wording sensitivity matter? | Passive context (immune to prompt fragility) | |

**Rule**: If the content is knowledge the agent needs every session, use passive context. If the content is a procedure the agent executes on command, or knowledge that only some tasks need, use a skill. Claude Code loads a skill's body only when it is used, while passive context costs tokens in every session ([best practices](https://code.claude.com/docs/en/best-practices)).

### Why Passive Context Outperforms Skills for Knowledge

1. **Zero decision points**: Content is always available. No agent judgment about when to look it up.
2. **Consistent availability**: Loaded every turn via system prompt. Skills load only when invoked.
3. **No sequencing failures**: No risk of retrieving documentation too late or in the wrong order.
4. **Instruction-insensitive**: Minor prompt changes do not affect availability.

### Migration Checklist: Skill to Passive Context

When a skill is knowledge-heavy with minimal tool use:

- [ ] Extract knowledge content from SKILL.md
- [ ] Compress to pipe-delimited format (<8KB target)
- [ ] Add to AGENTS.md or an @imported file
- [ ] Measure token delta (before/after)
- [ ] Verify protocol compliance still passes
- [ ] Deprecate or simplify the original skill

### Token Budget

Passive context files have token budgets enforced by CI:

| File | Budget | Rationale |
|------|--------|-----------|
| AGENTS.md | 2000 tokens | Primary passive context |
| memory-index.md | 4000 tokens | Retrieval index |

Compression target: 60-80% reduction from source material using pipe-delimited format.

### Compression Format

```text
[Section Name]
|key concept: brief description (see: path/to/detail.md)
|another concept: brief description
```

This format maintains discoverability while minimizing token usage. Full documentation lives in referenced files loaded on demand.

---

## Maintenance Burden Assessment

Before creating a skill, estimate maintenance:

| Factor | Low Burden | High Burden |
|--------|------------|-------------|
| Dependencies | None/stable | External APIs, tools |
| Update frequency | Rare | Weekly+ |
| Gate complexity | Simple checks | Complex validation |
| Documentation | Self-explanatory | Requires examples |

**Threshold**: If total burden is "High" in ≥2 factors, reconsider skill necessity.

---

## Metrics

Track skill health:

| Metric | Target | Action if Missed |
|--------|--------|------------------|
| Invocation frequency | >3x/week | Consider deprecation |
| Success rate | >90% | Review gates, update procedure |
| Bypass rate | <5% | Strengthen enforcement |
| Maintenance incidents | <1/month | Simplify or deprecate |

---

## Skill Retirement Criteria

Remove skills when:

- [ ] Invocation <1x/month for 3 months
- [ ] Success rate <70%
- [ ] Maintenance exceeds value
- [ ] Superseded by better approach (e.g., MCP tool)

---

## Related Documents

- [SKILL-PHASE-GATES.md](./SKILL-PHASE-GATES.md): Gate implementation
- [ADR-064](../../.project-toolkit/architecture/ADR-064-commands-to-skills-migration.md): Skills are the single user-invocable surface
- [ADR-033](../../.project-toolkit/architecture/ADR-033-routing-level-enforcement-gates.md): Routing-level enforcement gates
- [Agent Design Principles](./agent-design-principles.md): Agent creation criteria
- [SkillForge](../../.claude/skills/SkillForge/SKILL.md): Meta-skill for production-ready skill creation
- [Vercel Passive Context Research](../../.project-toolkit/analysis/vercel-passive-context-vs-skills-research.md): Evidence for passive context over skills

---

*Governance Version: 1.4*
*Established: 2025-12-30*
*Updated: 2026-04-11 - Added Skill vs Passive Context decision framework (Vercel research)*
*Debate Reference: critic recommendation (agent aabd3d0)*
