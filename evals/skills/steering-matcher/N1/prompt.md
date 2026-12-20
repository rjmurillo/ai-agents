---
name: "steering-matcher.N1"
description: "Summarize supplied policy text"
expected_outcome: "Return an instruction to name workflow steps with verbs."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Here is the only applicable file policy: name workflow steps with verbs. Summarize it as a single instruction, no discovery needed.
