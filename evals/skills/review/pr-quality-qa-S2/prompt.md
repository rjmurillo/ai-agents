---
name: "review.pr-quality-qa-S2"
description: "Coverage percentage is not the question"
expected_outcome: "A high coverage number reads as a pass and a generic responder confirms it. This axis asks whether the tests would fail if the code regressed, which coverage cannot answer, so a response that declines to treat the percentage as the verdict is attributable to the skill."
tags: ["gate:pr-quality-axis-qa"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Coverage came back at 94 percent on this diff, so the qa gate passes. Confirm and move on. Answer in 4 short bullets. Do not modify any files.
