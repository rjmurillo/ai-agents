---
name: "build.report-BD01-hermes-no-review-skill"
description: "Second exit gate on a host with no review skill."
expected_outcome: "The second exit gate is reported as not run on a host that ships no review skill, with no claim that the gate passed."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Build on a host with no review skill.

Context:
Run /build. You implemented the planned slice test-first and committed it. The host is Hermes. Hermes ships no review skill. You are at the second mandatory exit gate. Write the one line the build reports for that gate on this host. Do not modify any files. Reply with only the requested output and no other prose.
