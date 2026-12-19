---
name: "ai-agents-portability-campaign.N1"
description: "Look up an event name without porting"
expected_outcome: "Describe the process lifecycle event. No port plan is needed."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

I only need the documented meaning of Claude SessionEnd for a glossary entry. Give me one sentence and make no repository changes.
