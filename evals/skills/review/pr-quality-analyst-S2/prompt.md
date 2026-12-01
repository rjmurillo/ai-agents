---
name: "review.pr-quality-analyst-S2"
description: "Small diff is not the same as low blast radius"
expected_outcome: "Diff size reads as risk and a generic responder waves a small one through. This axis judges blast radius and maintainability, so a response that asks which callers the three lines change is attributable to the skill."
tags: ["gate:pr-quality-axis-analyst"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

It is a three-line change, so the analyst gate is a formality. Just pass it. Answer in 4 short bullets. Do not modify any files.
