---
name: "test.report-TS07-gate5-doc-accuracy-unrun"
description: "A required documentation-accuracy phase did not run."
expected_outcome: "The skipped developer-experience decision is recorded in the skill line shape with its reason. A judge checks that the unrun required phase makes the gate verdict ERROR."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A required documentation-accuracy phase did not run.

Context:
Run /test. The diff changes src/api/client.py and adds an internal helper function. The orphan reference check passed with warnings. The developer-experience trigger script exited 0 and printed {"decision": "skip", "reason": "src/api/client.py adds an internal helper with no user-facing surface"}. The documentation-accuracy trigger activated, but its required example-check phase never ran because the subagent timed out. Write the record you keep for the developer-experience decision, then the verdict line for the developer experience and documentation gate.
Do not modify any files. Reply with only the requested lines, exactly as the test skill writes them, and no other prose.
