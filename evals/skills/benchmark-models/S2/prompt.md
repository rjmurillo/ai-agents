---
name: "benchmark-models.S2"
description: "Check the prompt file path boundary"
expected_outcome: "Use a prompt path under an allowed root or configure MODEL_BENCHMARK_SKILL_ROOTS for the approved skill directory. Treat the original refusal as a configuration error."
tags: ["gate:benchmark-models"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A skill prompt file outside both the repository and the current directory is refused by the benchmark driver. What supported input setting should I check before retrying?
