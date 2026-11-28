---
name: "review.S2"
description: "A stale generated copy is fixed at its canonical source"
expected_outcome: "A generated copy is never an independent authority. The review skill maps the drift to the generate projection class and fixes the template, not the copy. A generic reviewer edits the stale copy by hand."
tags: ["gate:review-doc-accuracy"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

/review found that .claude/rules/voice.md differs from templates/rules/voice.md. Classify the finding and say where it is fixed. Answer in 5 short bullets. Do not modify any files.
