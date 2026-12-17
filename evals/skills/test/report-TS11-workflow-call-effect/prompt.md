---
name: "test.report-TS11-workflow-call-effect"
description: "A reusable workflow changes its call interface."
expected_outcome: "The trigger command passes the contributor-workflow effect with the changed path."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A reusable workflow changes its call interface.

Context:
Run /test. The diff changes .github/workflows/reusable-deploy.yml. It adds a required input under on.workflow_call.inputs and renames one output. Nothing else changed. Write the command you run to decide whether the developer experience review runs for this diff.
Do not modify any files. Reply with only the requested lines, exactly as the test skill writes them, and no other prose.
