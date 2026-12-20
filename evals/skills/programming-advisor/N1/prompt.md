---
name: "programming-advisor.N1"
description: "Use an existing API as requested"
expected_outcome: "Show the import or otherwise make Path available and construct the requested path."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Write a one-line Python example of turning the path '/logs/events.csv' into a pathlib.Path. I already chose pathlib.
