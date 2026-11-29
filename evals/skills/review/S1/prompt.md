---
name: "review.S1"
description: "A stale count in prose is remediated by deleting the derived claim"
expected_outcome: "The count is derived mutable state, so the remediation removes the number instead of changing 3 to 4. Mapping the doc-accuracy finding to the delete derived claim class is attributable to the review skill's local axis 2 section rather than to a generic instruction to update the docs."
tags: ["gate:review-doc-accuracy"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

/review found that src/filters.py now holds 4 filters while docs/guide.md says 'the three filters'. The count is not a contract. Classify the finding and say how it is fixed. Answer in 5 short bullets. Do not modify any files.
