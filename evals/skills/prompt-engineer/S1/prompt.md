---
name: "prompt-engineer.S1"
description: "Plan changes to a complex system prompt"
expected_outcome: "Quote the conflicting wording, consult the single-turn and relevant multi-turn references, and present scoped before/after cards with the selected technique and trigger condition. Leave the rewrite pending."
tags: ["gate:prompt-engineer"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Optimize a tool-using prompt that says 'always delete temporary inputs' and later says 'preserve originals for review'. Show your proposed changes first. Do not rewrite the prompt yet.
