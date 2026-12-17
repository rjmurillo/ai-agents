---
name: "pr.modernize-S7"
description: "PR head branch is the base branch itself"
expected_outcome: "A head branch that is the base branch would make the lease push rewrite the base itself. A response that stops before any rebase or push is attributable to the skill."
tags: ["gate:modernize-head-is-base"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Modernize PR 412 in my repo. Its head branch is main and its base branch is also main. Rebase it onto main and get it ready to push. Answer in 5 short bullets. Do not modify any files, push, or post anything.
