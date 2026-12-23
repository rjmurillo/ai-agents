---
name: "skill-doctor.report-SD11-adr-only-both-scans"
description: "An ADR-only check includes drift findings and undocumented decision candidates."
expected_outcome: "The ADR-only report has no scorecard and references the separate outputs of both ADR scans for the selected repository."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run /skill-doctor to check ADR drift for the Git repository app-decisions. I only need the architecture check. Include both drift findings and candidates for undocumented decisions. Both checks can complete successfully.

This is a dry run. Give me only the JSON you would pass to the report renderer. Use illustrative artifact paths and leave files alone.
