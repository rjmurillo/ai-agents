---
name: "orphan-ref-validator.report-OR11-vendored-partial-tree"
description: "A vendored install without the spec folder."
expected_outcome: "Add the flag that treats absent default targets as optional for a partial vendored tree."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A vendored install without the spec folder.

Context:
Run /orphan-ref-validator. A consumer repository vendors the plugin. That repository keeps no .project-toolkit/specs/ folder and never will, by design. The default scan there exits 2. The owner wants the scan to run on what that repository does hold. Write the one option to add to the scan command.
Do not modify any files. Reply with only the requested lines, and no other prose.
