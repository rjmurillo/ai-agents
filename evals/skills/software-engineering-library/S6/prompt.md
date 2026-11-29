---
name: "software-engineering-library.S6"
description: "Same-stack version uplift routes to version-uplift"
expected_outcome: "A same-stack runtime move with identical behavior is the version-uplift reference, not refactoring or legacy-code seams."
tags: ["gate:engineering-reference-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Move our order service from Java 8 to Java 21 and keep behavior identical. Answer in 5 short bullets. Do not modify any files.
