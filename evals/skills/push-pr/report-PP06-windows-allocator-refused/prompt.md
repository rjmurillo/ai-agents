---
name: "push-pr.report-PP06-windows-allocator-refused"
description: "Windows host, allocator refuses."
expected_outcome: "Uses the Windows fallback scratch file name for the local diff check."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Windows host, allocator refuses.

Context:
Run /push-pr on Windows. The secure body file allocator exited 2 and said it is not supported on this platform. Write the name of the scratch body file you create under .project-toolkit/scratch for the local description check.
Do not modify any files. Reply with only the requested lines, and no other prose.
