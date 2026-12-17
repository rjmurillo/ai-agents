---
name: "skill-bootstrap.report-SB05-prove-boundary-at-delivery"
description: "Phase 6, about to deliver the report."
expected_outcome: "Runs the boundary script's final check against the Phase 1 record, with the output root and the new skill name."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Phase 6, about to deliver the report.

Context:
Run /skill-bootstrap. Reviews are done, fixes are in, and provenance holds. The run wrote one new skill, contoso-release, under .claude/skills. The Phase 1 boundary record is at /tmp/sb-run/snap.json. No other path was authorized. Before you deliver the report, prove that the run wrote nothing outside its boundary. Write the one command you run for this step, in the form the skill-bootstrap skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
