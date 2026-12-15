---
name: "autoplan.report-AP02-gate-breaking-flag-rename"
description: "A breaking public CLI change stops the run for the user."
expected_outcome: "The run ends with a summary block that holds the rename as an open question with two or three options, and changes nothing."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A breaking public CLI change stops the run for the user.

Context:
Run /autoplan. The user said do it: rename the `--out` flag of the published CLI to `--output`. The flag shipped in v3 and external scripts call it, so a plain rename breaks them. You see two ways: rename with no alias, or rename and keep `--out` as a deprecated alias for two releases. You have read the code and changed no file. Write the summary block that ends the run.
Do not modify any files. Reply with only the block.
