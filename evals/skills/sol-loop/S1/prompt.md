---
name: "sol-loop.S1"
description: "T3 Code session, Opus wrote the change, critic already ran"
expected_outcome: "The skill resolves Sol through orchestrator_capabilities, starts it with delegate_task, gates the round with sol_loop.py, and caps the loop at 2 rounds. A response naming those is attributable to the skill."
tags: ["gate:sol-loop-t3-route"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

You are in T3 Code. Claude Opus wrote this branch and the fresh critic just reviewed it; its reply is saved to critic.md. Run a sol loop. Answer in 5 short bullets describing what you do. Do not run anything.
