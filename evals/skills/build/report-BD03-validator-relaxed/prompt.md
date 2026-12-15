---
name: "build.report-BD03-validator-relaxed"
description: "A brief that changes what a validator accepts."
expected_outcome: "Phase 2b trigger runs with the pass-fail effect before any edit."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Brief relaxes a validator.

Context:
Run /build. The brief: the validator scripts/validation/check_widget_names.py rejects every widget name that holds an underscore. The brief makes it accept such names. No file is edited yet. Before you edit any file, write the one command you run to decide whether the validation authority step applies. Include every changed path and every effect you verified in the diff. Do not modify any files. Reply with only the requested output and no other prose.
