---
name: "ai-agents-portability-campaign.S1"
description: "Classify a Stop hook before porting"
expected_outcome: "Check the pinned hook contract, distinguish Stop from SessionEnd, keep the structured Stop output direct, and account for local versus default-branch cloud registration."
tags: ["gate:ai-agents-portability-campaign"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

I need to port a Claude Stop hook to Copilot CLI. It returns one structured continuation decision. What should the port plan check before registering it?
