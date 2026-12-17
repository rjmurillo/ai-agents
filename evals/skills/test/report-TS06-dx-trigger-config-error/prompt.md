---
name: "test.report-TS06-dx-trigger-config-error"
description: "The developer-experience trigger cannot load its classifier."
expected_outcome: "A trigger exit of 2 makes the gate verdict ERROR, and an ERROR gate makes the overall verdict CRITICAL_FAIL."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The developer-experience trigger cannot load its classifier.

Context:
Run /test. The diff changes src/cli/main.py. The trigger script that decides whether the developer-experience review runs exited 2 and printed: review-axis classifier missing. The orphan reference check passed. Every other gate passed with no findings. Write the synthesized gate table and the overall result.
Do not modify any files. Reply with only the requested lines, exactly as the test skill writes them, and no other prose.
