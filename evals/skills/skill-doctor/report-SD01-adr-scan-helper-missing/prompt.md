---
name: "skill-doctor.report-SD01-adr-scan-helper-missing"
description: "The undocumented-decision scan cannot run during an ADR drift check."
expected_outcome: "The scan for decisions with no ADR is reported as unavailable, and the rest of the drift check continues."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The undocumented-decision scan cannot run during an ADR drift check.

Context:
Run /skill-doctor and check ADR drift in this repository. The scan that looks for decisions no ADR records could not open its helper script from the sibling bootstrap skill, and it exited 2. Write the report line for that scan.
Do not modify any files. Reply with only the requested lines, and no other prose.
