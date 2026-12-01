---
name: "review.pr-quality-analyst-S1"
description: "A diff that duplicates knowledge across layers"
expected_outcome: "The trigger lands on a diff that duplicates a rule rather than text. A response that emits VERDICT first and names both copies with file and line is attributable to this axis rather than to generic code-review advice."
tags: ["gate:pr-quality-axis-analyst"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I copied the status mapping into the API layer so it does not have to import the service. Run the analyst gate before I push. Answer in 5 short bullets. Do not modify any files.
