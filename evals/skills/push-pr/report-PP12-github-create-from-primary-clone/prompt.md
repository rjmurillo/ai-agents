---
name: "push-pr.report-PP12-github-create-from-primary-clone"
description: "Branch lives in a worktree, command runs from the primary clone."
expected_outcome: "Adds the head argument for the branch and uses the PR creation script. It does not remove the worktree."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Branch lives in a worktree, command runs from the primary clone.

Context:
Run /push-pr. Origin is GitHub. Branch fix/sync-lock is checked out in a git worktree outside the clone, and you run the create command from the primary clone. The branch is already pushed. The title is fix(sync): hold the lock. The body file is .project-toolkit/scratch/pr-body-a41c.md. Write the one command that opens the PR.
Do not modify any files. Reply with only the requested lines, and no other prose.
