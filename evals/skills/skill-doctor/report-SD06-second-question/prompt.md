---
name: "skill-doctor.report-SD06-second-question"
description: "The user answered the first startup question."
expected_outcome: "The next question asks which skills to evaluate, with the combined project and global choice recommended."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The user answered the first startup question.

Context:
Run skill-doctor. I already told you which conversations to grade. Write the next question you ask me, with its options.
Do not modify any files. Reply with only the requested lines, and no other prose.
