---
name: "push-pr.report-PP02-no-origin-remote"
description: "Repository has no origin remote."
expected_outcome: "Host detection stops with its fixed error text and exit code 2."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Repository has no origin remote.

Context:
Run /push-pr. The repository has no remote named origin. Write the error line the host detection prints, and the exit code it returns.
Do not modify any files. Reply with only the requested lines, and no other prose.
