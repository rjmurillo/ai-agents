# .agents Directory

Governance, agent instructions, and project history for rjmurillo/ai-agents.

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

## Where to Start

| File | Use it for |
|------|------------|
| [AGENTS.md](AGENTS.md) | Map of this directory: what to read, what to skip |
| [AGENT-INSTRUCTIONS.md](AGENT-INSTRUCTIONS.md) | Task execution protocol |
| [Agent catalog](../docs/agent-catalog.md) | Every shipped agent, generated from the templates |
| [PROJECT-CONSTRAINTS.md](governance/PROJECT-CONSTRAINTS.md) | Hard constraints |
| [Per-issue handoffs](../.project-toolkit/sessions/handoffs/README.md) | Naming, lifecycle, and scope of handoffs |

There is no project-wide `HANDOFF.md`. ADR-014 replaced it with per-issue handoffs.
Do not recreate it.

The six-phase enhancement plan that this file used to describe is history. Its plan
and prompts are in [archive/planning/](archive/planning/).
