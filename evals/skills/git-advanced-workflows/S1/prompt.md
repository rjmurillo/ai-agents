---
name: "git-advanced-workflows.S1"
description: "Find a lost commit without moving the branch"
expected_outcome: "Find the former commit in git reflog, inspect it, and create a recovery branch at that exact commit while leaving the current branch and worktree alone."
tags: ["gate:git-advanced-workflows"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

My last local commit disappeared after a reset. I have uncommitted work now. How can I recover the lost tip without rewriting my current branch?
