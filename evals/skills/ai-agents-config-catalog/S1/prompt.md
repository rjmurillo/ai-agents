---
name: "ai-agents-config-catalog.S1"
description: "Explain a test-suite opt-in"
expected_outcome: "Identify AI_AGENTS_PYTEST_FULL_SUITE_LOCALLY, explain that it accepts 1 or unset and rejects true, and explain its effect on testmon and local partitions."
tags: ["gate:ai-agents-config-catalog"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

An old contributor note says to set the full local pytest switch to true. What value does the repo actually accept and what does the switch change?
