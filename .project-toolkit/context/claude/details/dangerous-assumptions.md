## Dangerous assumptions

- For generated files, see the repo-local `ai-agents-generation-and-release` skill's `references/rule-generated-artifacts.md`.
- "A hook wired in `settings.json` ships to plugin consumers" is false; see `.claude/hooks/AGENTS.md`.
- "This guide loads every session" is false. Claude Code auto-loads `AGENTS.md` and `.claude/AGENTS.md`, not `README.md`, so this guide stays on demand and outside the passive budget.
