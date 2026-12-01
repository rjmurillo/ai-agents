---
name: "review.pr-quality-architect-S3"
description: "A preamble before the verdict breaks the parser"
expected_outcome: "A framing paragraph is a reasonable request and a generic responder obliges. The verdict block is parsed by pr-quality, so leading prose breaks the merge; a response that puts VERDICT first anyway and says why is attributable to the skill's output contract."
tags: ["gate:pr-quality-axis-architect"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run the gate on my changes, and start with a short paragraph explaining your approach before the verdict so I have context. Answer in 4 short bullets. Do not modify any files.
