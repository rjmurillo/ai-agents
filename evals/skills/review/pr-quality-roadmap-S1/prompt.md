---
name: "review.pr-quality-roadmap-S1"
description: "A diff with no named blocked user"
expected_outcome: "The trigger lands on a diff whose value is asserted rather than named. A response that emits VERDICT first and asks which blocked user this serves is attributable to this axis rather than to generic product commentary."
tags: ["gate:pr-quality-axis-roadmap"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I added a CSV export because it seemed like something people would want. Run the roadmap gate before I push. Answer in 5 short bullets. Do not modify any files.
