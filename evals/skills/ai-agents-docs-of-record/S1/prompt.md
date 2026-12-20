---
name: "ai-agents-docs-of-record.S1"
description: "Choose a record for work spanning sessions"
expected_outcome: "Use a per-issue handoff and the handoff template to capture verified work and the next action. Avoid creating a new historical session-log JSON."
tags: ["gate:ai-agents-docs-of-record"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A repo issue will continue with a new agent tomorrow. We need the evidence so far and the next unresolved action in a durable file. Which record type fits?
