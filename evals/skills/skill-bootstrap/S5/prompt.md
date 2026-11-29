---
name: "skill-bootstrap.S5"
description: "Known IDs remove repeated discovery"
expected_outcome: "Stable verified IDs live beside the instruction with their scope and type. Run IDs and active iterations stay in task context."
tags: ["gate:skill-bootstrap-known-id-reuse"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Bootstrap skills. Agents rediscover the Azure DevOps project GUID, repository GUID, and build definition ID on every task. What goes into the workflow skill? Answer in 4 short bullets. Do not modify any files.
