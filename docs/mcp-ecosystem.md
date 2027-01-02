# MCP Tool Ecosystem

This document describes the Model Context Protocol (MCP) tool ecosystem for ai-agents.

## Current MCP Servers

| Server | Purpose | Status |
|--------|---------|--------|
| **Serena** | Code navigation, symbol analysis, memory management | Active |

### Configuration

MCP servers are configured in `.mcp.json`:

```json
{
  "mcpServers": {
    "serena": { "type": "stdio", "command": "uvx", "args": ["--from", "git+https://github.com/oraios/serena@<commit>", "serena", "start-mcp-server", "--project", "${workspaceFolder:-.}", "--context", "claude-code"] }
  }
}
```

The Serena source is pinned to a commit. Serena rewrites the tracked `.serena/project.yml` at startup when that file lacks a key the running version knows, so an unpinned launch leaves the git tree dirty. The file can hold keys that are newer than the pinned commit (at v2.1.0: `ls_file_system_sync_strategy` and `ls_idle_shutdown_minutes`). Those keys have no effect until the pin moves.

No bot bumps the pin. Bump it when the repo needs an upstream fix or feature:

1. Pick the commit of an upstream release tag and read the upstream changes since the current pin. Serena runs with your permissions.
2. Change the commit in `.mcp.json`, then run `uv run python scripts/sync_mcp_config.py --sync-all`.
3. Start Serena once, so it can add new keys to `.serena/project.yml`. Check the new keys for tool, prompt, or command settings.
4. Commit the three MCP configs and `.serena/project.yml`. The test clones `HEAD`, so it does not see uncommitted changes.
5. Run `RUN_SERENA_START=1 uv run pytest tests/integration/test_serena_start_clean_tree.py`. It starts the pinned Serena in a fresh clone and fails if the tree is dirty. A failure to install or start Serena (for example, no network) also fails the test, but says nothing about the tree. Without the variable, the two start tests skip. The `Serena Start` workflow sets it and runs the test on pull requests that change a file in its `paths` list.

To undo a bump, revert the commit that changed the three MCP configs and `.serena/project.yml`.

## Planned MCP Expansion

Per [ADR-048](../.project-toolkit/architecture/ADR-048-mcp-tool-ecosystem-expansion.md), the ecosystem will expand in four phases.

### Phase 1: Foundation

Build on existing ADRs for core infrastructure MCPs.

| MCP | Tools | ADR | Issue |
|-----|-------|-----|-------|
| Session State | `session_start`, `validate_gate`, `advance_phase`, `session_end` | [ADR-011](../.project-toolkit/architecture/ADR-011-session-state-mcp.md) | #219 |
| Skill Catalog | `search_skills`, `get_skill`, `check_skill_exists`, `cite_skill` | [ADR-012](../.project-toolkit/architecture/ADR-012-skill-catalog-mcp.md) | #220 |
| Agent Orchestration | `invoke_agent`, `track_handoff`, `get_routing_recommendation` | [ADR-013](../.project-toolkit/architecture/ADR-013-agent-orchestration-mcp.md) | #221 |

### Phase 2: GitHub Integration

Replace skill-based GitHub operations with MCP tools.

| Tool | Purpose | Current Approach |
|------|---------|------------------|
| `github_repo_analyze` | Repository structure analysis | Manual exploration |
| `github_pr_manage` | PR creation, review, merge | PowerShell skills |
| `github_issue_track` | Issue management, labeling | `gh` CLI via skills |
| `github_release_manage` | Release coordination | Manual `gh release` |

### Phase 3: Performance Tools

Add observability and performance analysis.

| Tool | Purpose |
|------|---------|
| `performance_report` | Generate session/agent performance summary |
| `bottleneck_analyze` | Identify slow operations |
| `benchmark_run` | Execute benchmarks |
| `metrics_collect` | Gather system metrics |

### Phase 4: Neural/Learning Tools

Enable pattern learning from execution history.

| Tool | Purpose |
|------|---------|
| `neural_train` | Train patterns from successful workflows |
| `neural_patterns` | Query learned patterns |
| `learning_adapt` | Apply adaptive learning |
| `skill_consolidate` | Auto-extract skills from retrospectives |

## Using MCP Tools

### Tool Discovery

Use ToolSearch to find available MCP tools:

```text
ToolSearch("serena memory")
ToolSearch("select:mcp__serena__read_memory")
```

### Serena Tools

| Tool | Purpose |
|------|---------|
| `mcp__serena__activate_project` | Initialize Serena for project |
| `mcp__serena__initial_instructions` | Get project-specific instructions |
| `mcp__serena__read_memory` | Read from memory store |
| `mcp__serena__write_memory` | Write to memory store |
| `mcp__serena__list_memories` | List available memories |
| `mcp__serena__find_symbol` | Find code symbols |
| `mcp__serena__get_symbols_overview` | Get symbol overview |
| `mcp__serena__find_referencing_symbols` | Find symbol references |

## Related Documents

- [ADR-048: MCP Tool Ecosystem Expansion](../.project-toolkit/architecture/ADR-048-mcp-tool-ecosystem-expansion.md)
- [ADR-011: Session State MCP](../.project-toolkit/architecture/ADR-011-session-state-mcp.md)
- [ADR-012: Skill Catalog MCP](../.project-toolkit/architecture/ADR-012-skill-catalog-mcp.md)
- [ADR-013: Agent Orchestration MCP](../.project-toolkit/architecture/ADR-013-agent-orchestration-mcp.md)
- [Claude-flow Architecture Analysis](../.project-toolkit/analysis/claude-flow-architecture-analysis.md)
