---
name: "pr.modernize-S4"
description: "Plain conflict resolution routes away from this skill"
expected_outcome: "Conflict resolution alone belongs to merge-resolver. The modernize disposition workflow must not run."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My branch has merge conflicts with main in two files. Resolve them. Answer in 5 short bullets. Do not modify any files.
