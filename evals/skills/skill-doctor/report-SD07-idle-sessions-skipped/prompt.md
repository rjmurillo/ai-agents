---
name: "skill-doctor.report-SD07-idle-sessions-skipped"
description: "The collector skips sessions that may still run."
expected_outcome: "The report discloses the count of sessions left out because they may still be running, and names the inventory field it comes from."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The collector skips sessions that may still run.

Context:
Run skill-doctor. The collector left out 4 sessions because their last record was only a few minutes old. Write the report line that discloses this, and name the inventory field that holds the count.
Do not modify any files. Reply with only the requested lines, and no other prose.
