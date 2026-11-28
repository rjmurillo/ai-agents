---
name: "review.S4"
description: "A dated retrospective finding stays out of the verdict"
expected_outcome: "A dated retrospective is historical evidence, not an evergreen contract. The review skill reports it as info and leaves it out of the verdict, so no remediation class applies. A generic reviewer rewrites the old number."
tags: ["gate:review-doc-accuracy"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

/review's doc-accuracy axis flagged a 2026-03-02 measurement in .agents/retrospective/2026-03-02-sweep.md that no longer matches the code. How does it affect the verdict? Answer in 4 short bullets. Do not modify any files.
