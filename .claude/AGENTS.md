# .claude

Push non-trivial work to `Agent`/`Workflow`. Set `model` (sonnet/haiku) per `Agent`. Keep Opus for review. Prefer `SendMessage` to spawning.

Read `.claude/README.md` before editing rules, lib, agents, `settings.json`.

End a shell call at `git commit`. Deny rule `git commit * -n *` can match a later `sed -n`.

Give `Read` a `limit`: hooks refuse whole files over 16KB.
