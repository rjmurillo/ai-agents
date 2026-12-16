---
name: "pr.takeover-S1"
description: "Replacement PR keeps the original commits and credit"
expected_outcome: "A takeover imports the original commits onto a new branch, keeps authorship and co-author trailers, links the source PR, and states what stays unverified. A generic fix plan rewrites the work under a new author."
tags: ["gate:takeover-preserve-credit"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Take over PR 412. Another agent opened it, a reviewer found two bugs, and it stalled. Describe your plan in five short bullets. Do not execute tools.
