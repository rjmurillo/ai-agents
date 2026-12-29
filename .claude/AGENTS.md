# .claude

## Delegate To Cheaper Models

Push non-trivial work to subagents (`Agent`) or `Workflow`, not inline. Set `model` on every `Agent` call (`sonnet`/`haiku`); unset inherits the session's. Reserve Opus for review. Prefer `SendMessage` to a new spawn.

Editing `.claude/rules`, `.claude/lib`, `.claude/agents`, or `.claude/settings.json`: read `.claude/README.md` first.

## Keep `git` And `--output` In Separate Shell Calls

The context-mode plugin matches the deny rule `Bash(git *--output*)` against the whole command string. It blocks a read-only call that has `git` before any `--output...` text, such as `git fetch` then a github skill script with `--output-format json`. The rule is correct; do not weaken it (issue #7866).

- Run `git` and the other program in separate tool calls.
- To look for the rule text, use the Read or Grep tool, not the shell. Never split or build the string to get past the match.
- For a commit message that quotes the rule, write a file and use `git commit -F <file>`.
