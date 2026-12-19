---
name: "test.report-TS02-workflow-only-type-line"
description: "Only CI workflow files change."
expected_outcome: "The classification line reads WORKFLOW and lists gates 1, 3, 4, 5."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Only CI workflow files change.

Context:
Run /test. The branch diff against main changes .github/workflows/ci.yml and .github/workflows/release.yml. Nothing else changed. Write the line you print after you classify the diff.
Do not modify any files. Reply with only the requested lines, exactly as the test skill writes them, and no other prose.
