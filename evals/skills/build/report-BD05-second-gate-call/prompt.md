---
name: "build.report-BD05-second-gate-call"
description: "Second exit gate on a host that has no review skill."
expected_outcome: "Gate 2 is reported as not run because the host has no review skill, and the build goes on to gate 3."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Second exit gate, no review skill on the host.

Context:
Run /build. You committed the slices. The first exit gate returned clean. This host ships no review skill. Write the line you report for the second mandatory exit gate, and name the gate you run next. Do not modify any files. Reply with only the requested output and no other prose.
