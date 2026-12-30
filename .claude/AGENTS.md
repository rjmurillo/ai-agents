# .claude

## Delegate To Cheaper Models

Push non-trivial work to subagents (`Agent`) or `Workflow`, not inline. Set `model` on every `Agent` call (`sonnet`/`haiku`); unset inherits the session's. Reserve Opus for review. Prefer `SendMessage` to a new spawn.

Editing `.claude/rules`, `.claude/lib`, `.claude/agents`, or `.claude/settings.json`: read `.claude/README.md` first.
