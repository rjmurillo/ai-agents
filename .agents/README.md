# AI Agents Enhancement Project

> **Repository**: rjmurillo/ai-agents
> **Goal**: Reconcile Kiro planning patterns, Anthropic agent patterns, and existing implementation
> **Timeline**: 12-18 sessions across 6 phases

---

## Plugin Consumer Guide

When installed as a Claude Code plugin, this project creates an `.agents/` directory in
consumer project roots. This directory stores analysis artifacts and governance
documents used by the plugin's hooks and skills. Session log creation is
discontinued; the plugin no longer writes new JSON session log files under
`.project-toolkit/sessions/`. Per-issue continuity handoffs under
`.project-toolkit/sessions/handoffs/` are unaffected and remain actively written.

### Directory Structure

| Path | Purpose | Safe to Delete |
|------|---------|----------------|
| `.project-toolkit/sessions/*.json` | Historical session logs (JSON), creation discontinued | Yes, loses history |
| `.project-toolkit/sessions/handoffs/` | Active per-issue continuity records, still written by every agent | No, deletes an open issue's continuity |
| `.project-toolkit/analysis/` | Generated analysis reports | Yes, regenerated on demand |
| `.project-toolkit/architecture/` | ADRs and design decisions | No, contains governance |
| `.agents/governance/` | Project constraints and policies | No, contains enforcement rules |
| `.project-toolkit/security/` | Security review artifacts | No, contains audit evidence |
| `.project-toolkit/critique/` | Plan critique results | Yes, regenerated on demand |

### Gitignore Recommendations

Add to your `.gitignore` if you do not want to track generated artifacts:

```gitignore
# Optional: exclude regenerable plugin artifacts
.project-toolkit/sessions/*.json
.project-toolkit/analysis/
.project-toolkit/critique/
```

Do not exclude `.project-toolkit/sessions/handoffs/`: those files are the active
per-issue continuity record, not regenerable history.

Do not exclude `.project-toolkit/architecture/`, `.agents/governance/`, or `.project-toolkit/security/`.
These contain decisions and policies that should be version-controlled.

### Directory Creation

The plugin creates directories with `os.makedirs(path, exist_ok=True)`. If your project
root is read-only, set `CLAUDE_PROJECT_DIR` to a writable location.

---

## Quick Start

1. Copy contents to your ai-agents repository's `.agents/` directory
2. Follow phase prompts in `PHASE-PROMPTS.md` for specific work

---

## File Inventory

| File | Purpose | Use When |
|------|---------|----------|
| **AGENT-INSTRUCTIONS.md** | Task execution protocol | Reference during all work |
| **PHASE-PROMPTS.md** | Phase-specific orchestrator prompts | Starting each phase |
| **planning/enhancement-PROJECT-PLAN.md** | Master 6-phase project plan | Track progress |
| **prompts/GENERATE-AGENT-SYSTEM-PROMPT.md** | Generate AGENT-SYSTEM.md | One-time setup |

---

## Project Phases

| Phase | Name | Sessions | Key Deliverables |
|-------|------|----------|------------------|
| 0 | Foundation | 1-2 | Directory structure, governance docs |
| 1 | Spec Layer | 2-3 | EARS templates, spec-generator agent |
| 2 | Traceability | 2-3 | Validation scripts, pre-commit hooks |
| 3 | Parallel Execution | 2-3 | Fan-out documentation, aggregation |
| 4 | Steering Scoping | 2-3 | Glob-based steering, token tracking |
| 5 | Evaluator-Optimizer | 2-3 | Evaluation rubric, regeneration loop |
| 6 | Integration Testing | 1-2 | End-to-end test, retrospective |

---

## Installation

```bash
# In your ai-agents repository
mkdir -p .project-toolkit/planning .project-toolkit/prompts .agents/governance .project-toolkit/specs .agents/steering

# Copy files
cp AGENT-INSTRUCTIONS.md .agents/
cp PHASE-PROMPTS.md .agents/
cp prompts/GENERATE-AGENT-SYSTEM-PROMPT.md .project-toolkit/prompts/

# Generate AGENT-SYSTEM.md using the prompt
# (delegate to the architect agent or use the technical-writing skill)
```

---

## Key Concepts

### EARS Requirements Format

```text
WHEN [precondition/trigger]
THE SYSTEM SHALL [action/behavior]
SO THAT [rationale/value]
```

### 3-Tier Spec Hierarchy

```text
requirements.md (EARS format)
    ↓ traced by
design.md (architecture decisions)
    ↓ traced by
tasks.md (atomic work items)
```

### Evaluator-Optimizer Loop

```text
Generator → Evaluator (score) → Accept (≥70%) or Regenerate (<70%, max 3)
```

### Steering Injection

```text
*.cs files → load csharp-patterns.md steering
src/claude/*.md → load agent-prompts.md steering
```

---

## Success Metrics

| Metric | Target |
|--------|--------|
| Traceability coverage | 100% |
| Token reduction (steering) | 30%+ |
| Evaluator quality improvement | +10% score |
| End-to-end test | Pass |

---

## Session Protocol Summary

**Start**:
1. Read context files (AGENT-SYSTEM, AGENT-INSTRUCTIONS, HANDOFF, PROJECT-PLAN)
2. Identify current phase/task
3. Delegate to orchestrator

**Execute**:
1. Work incrementally
2. Commit frequently (conventional commits)
3. Check off tasks

**End**:
1. Run the `retrospective` skill
2. Update HANDOFF.md
3. Commit all documentation
4. Verify clean state
