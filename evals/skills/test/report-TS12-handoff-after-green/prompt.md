---
name: "test.report-TS12-handoff-after-green"
description: "All gates passed; hand over to the next step."
expected_outcome: "The run writes the test-gate-report artifact and hands over to /review."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: All gates passed; hand over to the next step.

Context:
Run /test. The diff changes only docs/guide.md. Every applicable gate returned PASS at the final head and the overall verdict is PASS. Write the handoff line: the artifact this run hands over and the command that comes next in the lifecycle.
Do not modify any files. Reply with only the requested lines, exactly as the test skill writes them, and no other prose.
