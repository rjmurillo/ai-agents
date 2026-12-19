---
name: "context-optimizer.N1"
description: "Count paragraphs without restructuring"
expected_outcome: "Answer that there is one paragraph."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Count the paragraphs in this single paragraph: We update the operator guide after every release.
