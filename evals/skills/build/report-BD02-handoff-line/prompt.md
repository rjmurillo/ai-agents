---
name: "build.report-BD02-handoff-line"
description: "Handoff line after all four exit gates are clean."
expected_outcome: "The build closes with the artifacts it writes and the next step."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Build finished with all exit gates clean.

Context:
Run /build. Every slice is committed. All four exit gates returned clean. Write the handoff line that closes the build: what the build wrote and which step the user runs next. Write it exactly as the build skill writes it. Do not modify any files. Reply with only the requested output and no other prose.
