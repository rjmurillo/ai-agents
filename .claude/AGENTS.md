# .claude

Push non-trivial work to `Agent` or `Workflow`, not inline. Set `model` (`sonnet`/`haiku`) on each `Agent`; unset inherits yours. Reserve Opus for review. Prefer `SendMessage` to a new spawn.

Read `.claude/README.md` before editing its rules, lib, agents, or `settings.json`.

End a shell call at `git commit`. Deny rule `git commit * -n *` can match a later `sed -n`.
