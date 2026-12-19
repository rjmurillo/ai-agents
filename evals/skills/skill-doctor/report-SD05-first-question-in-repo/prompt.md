---
name: "skill-doctor.report-SD05-first-question-in-repo"
description: "Startup in a git checkout on a supported harness."
expected_outcome: "The first question asks which conversations to grade and recommends the current repository."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Startup in a git checkout on a supported harness.

Context:
Run skill-doctor. The current directory is inside a git checkout, and the harness is supported. Write the first question you ask me, with its options.
Do not modify any files. Reply with only the requested lines, and no other prose.
