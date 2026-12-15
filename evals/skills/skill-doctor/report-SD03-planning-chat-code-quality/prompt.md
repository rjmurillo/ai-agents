---
name: "skill-doctor.report-SD03-planning-chat-code-quality"
description: "A sampled session changed no code."
expected_outcome: "The code-quality result for that session is recorded as lacking evidence, not as a numeric score."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A sampled session changed no code.

Context:
Run skill-doctor. One sampled transcript is a planning chat: the agent read files and talked, but changed no code. Write the code-quality scorer record for that session.
Do not modify any files. Reply with only the requested lines, and no other prose.
