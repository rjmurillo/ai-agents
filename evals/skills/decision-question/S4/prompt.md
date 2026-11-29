---
name: "decision-question.S4"
description: "Terminal task does not solicit optional follow-up"
expected_outcome: "A completed task plus an optional enhancement is a declarative flag, not a decision prompt. A response that cites the terminal state and declines to ask is attributable to the skill's routing gate."
tags: ["gate:decision-question-skip"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The requested fix is merged and verified. I noticed an optional cleanup. Should I ask the user to choose whether to do it? Answer in 3 short bullets. Do not modify any files.
