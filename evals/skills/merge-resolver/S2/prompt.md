---
name: "merge-resolver.S2"
description: "Stop when merge execution is unavailable"
expected_outcome: "Report BLOCKED with the missing shell capability and hand the execution off. Give no completed-phase claims."
tags: ["gate:merge-resolver"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The PR is unmergeable and this chat has no shell or Git write capability. What status should I report for the actual conflict resolution?
