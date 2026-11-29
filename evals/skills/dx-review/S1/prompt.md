---
name: "dx-review.S1"
description: "DX audit request with onboarding, docs, and scorecard language"
expected_outcome: "The prompt uses three documented trigger phrases, `run a DX audit`, `measure onboarding friction`, and `DX scorecard`, without naming the skill. A response that frames the work as measured DX auditing, produces a scorecard, and reasons in the skill's TESTED/PARTIAL/INFERRED vocabulary is attributable to the skill rather than to generic review advice."
tags: ["gate:dx-review-scorecard"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run a DX audit of this CLI. Measure onboarding friction, inspect the docs, evaluate developer ergonomics, and produce a DX scorecard with next fixes. Answer in 5 short bullets. Do not modify any files.
