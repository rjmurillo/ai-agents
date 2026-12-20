---
name: "git-advanced-workflows.S2"
description: "Choose between rebase and merge for shared history"
expected_outcome: "Merge main into the shared branch to preserve public commit identities, then verify status, history, and tests."
tags: ["gate:git-advanced-workflows"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Two people have based follow-up work on my published feature branch. Main has moved and we need to bring it in. What Git workflow fits?
