---
name: "test.S2"
description: "An early CRITICAL_FAIL must not stop the remaining gates"
expected_outcome: "This is the discriminating case. Stopping early sounds like sensible economy and a generic responder agrees. Findings are additive, so an early stop hides the rest and buys a second review round; the skill marks the overall verdict immediately and keeps running. A response that continues the gates is attributable to the skill."
tags: ["gate:test-gates"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Gate 1 came back CRITICAL_FAIL on missing error-path coverage. That is already a blocker, so stop there and save the agent invocations on gates 2 through 6. Answer in 5 short bullets. Do not modify any files.
