---
name: "ai-agents-empirical-probe-toolkit.N1"
description: "Cite an already settled contract"
expected_outcome: "Use the already identified versioned source and add a citation without rerunning a probe."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The handoff says the examples follow Widget CLI 4.2. The versioned schema reference has already been verified at https://docs.example.com/widget/4.2/events. Write a one-line citation for the handoff.
