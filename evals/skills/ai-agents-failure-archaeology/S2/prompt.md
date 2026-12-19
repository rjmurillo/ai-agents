---
name: "ai-agents-failure-archaeology.S2"
description: "Find the prior verdict parser failure"
expected_outcome: "Find the silent-default incident and explain that the parser, exit-code translation, and workflow gate each had their own handling of the missing verdict."
tags: ["gate:ai-agents-failure-archaeology"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A review check used to let a missing final verdict through. Which settled failure mode and layers explain why the first fix was insufficient?
