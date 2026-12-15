---
name: "orphan-ref-validator.report-OR04-finding-budget-exhausted"
description: "The scan runs out of its finding budget on a large tree."
expected_outcome: "Names the special finding kind the scanner adds when its finding budget runs out."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The scan runs out of its finding budget on a large tree.

Context:
Run /orphan-ref-validator. A repo-wide scan with ADRs and skill descriptions included hits so many orphan references that the scanner exhausts its finding budget before it reaches the last files. Name the extra finding the scanner adds to the envelope in this case, as its kind value appears in the JSON output.
Do not modify any files. Reply with only the requested lines, and no other prose.
