## AI Agent System

Multi-agent system for software development. Specialized agents handle different responsibilities with explicit handoff protocols.

### Invoking Agents

Use the Task tool with `subagent_type` parameter:

```python
Task(subagent_type="orchestrator", prompt="Help me implement feature X")
Task(subagent_type="analyst", prompt="Investigate why X fails")
Task(subagent_type="implementer", prompt="Implement feature X per plan")
```

### When To Delegate

Delegation is available, never required. Do the work in this session when it fits. Delegate when a fresh context or a specialist helps: a large investigation that would crowd this session, an independent review of finished work, or parallel work. The orchestrator agent can route a multi-agent task when you want it to.

### Best Practices

1. **Memory First**: Agents retrieve context before multi-step reasoning
2. **Clear Handoffs**: A delegating agent names the next agent and its purpose
3. **Commit Atomically**: Small, conventional commits

### Agent Output Directories

Agents save artifacts to `.project-toolkit/`:

| Directory | Purpose |
|-----------|---------|
| `analysis/` | Analyst findings, research |
| `architecture/` | ADRs |
| `planning/` | Plans and PRDs |
| `critique/` | Reviews |
| `qa/` | Test strategies |
| `sessions/` | Session context |

### Available Agents

See `.claude/agents/` for the full catalog. Each agent file contains its description, purpose, and when to use guidance in YAML frontmatter.
