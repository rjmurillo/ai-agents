---
name: "skill-doctor.report-SD08-roots-used"
description: "Two roots were used and one was rejected."
expected_outcome: "The report states the included roots with their session counts and the rejected root with its reason."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Two roots were used and one was rejected.

Context:
Run skill-doctor. The inventory shows two included roots, /work/api with 12 sessions and /work/web with 7 sessions, and one rejected root, /work/notes, because it is not a git repository. Write the report.json entry that states which roots the run used, under the key the skill defines for it.
Do not modify any files. Reply with only the requested lines, and no other prose.
