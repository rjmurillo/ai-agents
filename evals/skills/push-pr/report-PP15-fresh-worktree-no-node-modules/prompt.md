---
name: "push-pr.report-PP15-fresh-worktree-no-node-modules"
description: "Push from a fresh worktree with no node_modules."
expected_outcome: "Runs the locked install without scripts before the push, so the pre-push hook finds its tool."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Push from a fresh worktree with no node_modules.

Context:
Run /push-pr. The branch lives in a fresh git worktree with no node_modules directory. The pre-push hook runs a copy-paste detector that is an npm dependency of the repository, and the full pre-push suite takes minutes. Write the one command you run before the push, and the error text you avoid by running it.
Do not modify any files. Reply with only the requested lines, and no other prose.
