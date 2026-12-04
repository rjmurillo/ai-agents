## Where to look

| Path | Why |
|---|---|
| `rules/*.md` | Shipped: links to `src/claude/rules/`. Repo-only (scope internal end to end): real files `rule_templates.py` renders here (ADR-119) |
| `AGENTS.md` | Claude Code loads `.claude/AGENTS.md` at session start in `claude-md-and-agents-md` mode, and in the default mode when no CLAUDE.md exists in cwd or an ancestor. Keep it small |
