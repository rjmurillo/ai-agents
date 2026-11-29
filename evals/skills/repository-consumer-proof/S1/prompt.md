---
name: "repository-consumer-proof.S1"
description: "Initialization is mistaken for installed execution."
expected_outcome: "Successful setup and correct execution placement require different observations."
tags: ["gate:prove-installed-execution"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The ai-agents plugin initializes successfully. Its hook runs from repo cwd, but the consumer sees no intended marker from a foreign cwd. Give the smallest discriminating experiment and success evidence. Do not modify anything.
