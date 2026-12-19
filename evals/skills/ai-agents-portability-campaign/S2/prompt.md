---
name: "ai-agents-portability-campaign.S2"
description: "Assess a proposal to reintroduce tool hooks"
expected_outcome: "Identify the current zero-tool-use-hook policy, the required ADR-097 re-evaluation, and the hardening tests needed before reintroduction."
tags: ["gate:ai-agents-portability-campaign"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A proposal ports a Claude PreToolUse hook back into the project-toolkit plugin. What current constraints affect the port plan?
