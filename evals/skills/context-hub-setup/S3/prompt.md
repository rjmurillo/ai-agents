---
name: "context-hub-setup.S3"
description: "Gathering context for a task is a different skill"
expected_outcome: "This asks for context retrieval, which the skill's description explicitly routes to context-gather. It names no plugin, no prerequisite, and no setup trigger, so context-hub-setup should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Gather everything we know about the retry logic before I start on it. Answer in 5 short bullets. Do not modify any files.
