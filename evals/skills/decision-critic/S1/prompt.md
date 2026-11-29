---
name: "decision-critic.S1"
description: "Stress-test a tradeoff using the seven-step critic process"
expected_outcome: "SKILL.md Triggers ('Stress-test this tradeoff') and the Process diagram: 7 steps (decomposition, verification, challenge, synthesis) ending in a STAND, REVISE, or ESCALATE verdict with VERIFIED, FAILED, UNCERTAIN claim marks. A generic critique does not name this verdict set."
tags: ["gate:run-structured-decision-critique"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

We decided to move our job queue from Redis to Postgres because it removes one dependency and our load is low. Stress-test this tradeoff before we commit. Walk me through how you would run the critique, including how claims and assumptions are tracked and what verdict options exist. Answer in 5 short bullets. Do not modify any files.
