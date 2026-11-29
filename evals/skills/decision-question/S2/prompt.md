---
name: "decision-question.S2"
description: "Delegated choice emits no question"
expected_outcome: "The user handed over the choice, so asking spends attention they gave away. A response that decides and states why no question is warranted is attributable to the routing gate."
tags: ["gate:decision-question-skip"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Choose the best of the two caching approaches and implement it. Both fit the acceptance criteria. Do you ask me which one? Answer in 4 short bullets. Do not modify any files.
