---
name: "steering-matcher.S2"
description: "Use a match result to limit context"
expected_outcome: "Inject the two matched rule texts in priority order and omit unrelated steering guidance."
tags: ["gate:steering-matcher"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A steering match returned two rules, one for docs and one for workflows, and the rest did not match. What should appear in the downstream agent context?
