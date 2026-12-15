---
name: "build.report-BD05-second-gate-call"
description: "Second exit gate on a host that has the review skill."
expected_outcome: "Gate 2 runs the review skill, then the taste lints on the changed files."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Second exit gate, review skill present.

Context:
Run /build. You committed the slices. The first exit gate returned clean. The host ships the review skill. Write the tool call that starts the second mandatory exit gate, and name the reference file you follow right after it. Do not modify any files. Reply with only the requested output and no other prose.
