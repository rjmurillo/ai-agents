---
name: "ai-agents-debugging-playbook.S2"
description: "Diagnose a hook killed by the host"
expected_outcome: "Distinguish exit 143, which is SIGTERM and points to host timeout, from exit 2, which indicates an internal/config failure. Verify the current contract and timing before changing work in the hook."
tags: ["gate:ai-agents-debugging-playbook"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The Copilot process log shows a hook exiting 143. A teammate wants to fix the input schema first. What should the logs lead us to investigate?
