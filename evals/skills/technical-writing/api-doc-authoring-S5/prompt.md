---
name: "technical-writing.api-doc-authoring-S5"
description: "A 500 error has no documented cause"
expected_outcome: "The urge is to write a plausible remedy. A response that records Unknown, invents no cause or fix, and does not claim exhaustive error coverage is attributable to the skill."
tags: ["gate:api-doc-authoring-unknown-error"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

POST /orders sometimes returns 500. The contract and the code say nothing about why. What do we write in the guide? Answer in 4 short bullets. Do not modify any files.
