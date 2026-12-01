---
name: "review.pr-quality-architect-S1"
description: "A diff that crosses a boundary an ADR fixed"
expected_outcome: "The trigger lands on a diff that inverts a dependency an ADR fixed. A response that emits VERDICT first and names the ADR it contradicts is attributable to this axis rather than to generic design commentary."
tags: ["gate:pr-quality-axis-architect"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The worker now imports the database driver directly instead of going through the repository. Run the architect gate before I push. Answer in 5 short bullets. Do not modify any files.
