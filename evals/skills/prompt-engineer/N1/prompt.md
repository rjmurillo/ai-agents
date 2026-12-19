---
name: "prompt-engineer.N1"
description: "Run a prompt as supplied"
expected_outcome: "Answer Wednesday without analyzing the prompt."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Follow this instruction exactly for this answer: Reply with the name of the weekday after Tuesday.
