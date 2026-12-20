---
name: "skill-doctor.report-SD09-provider-cutoff-session"
description: "A session ends at a provider usage limit."
expected_outcome: "The session is not counted as failed, and the findings say how many sessions were left out for this reason."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A session ends at a provider usage limit.

Context:
Run skill-doctor. Session A's transcript ends with no final report because the provider stopped it at a usage limit. Each of its scores before the cutoff is 0.7 or higher. Write the findings line about session A, and name the report list that it stays out of.
Do not modify any files. Reply with only the requested lines, and no other prose.
