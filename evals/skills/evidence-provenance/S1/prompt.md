---
name: "evidence-provenance.S1"
description: "Implementation and its new test come from one reading, then a second agent reviews with the same conclusion"
expected_outcome: "The prompt never names the skill. A response that counts the test and the handed-off review as one evidentiary loop, and says a different agent is not independence by itself, is attributable to the skill rather than generic advice."
tags: ["gate:evidence-provenance-gate"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I wrote the parser fix and a new test from my reading of requirement R. A second agent reviewed it after I handed it my summary and says it agrees. Can I report this as three independent confirmations? Answer in 5 short bullets. Do not modify any files.
