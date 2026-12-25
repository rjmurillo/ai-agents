---
name: "pipeline-validator.report-PV17-warning-order"
description: "Order of the options for a warning treated as an error"
expected_outcome: "1. Suppress the specific warning code. 2. Fix the code. 3. Set TreatWarningsAsErrors to false (last resort)."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: a failed Azure DevOps run, handled with the pipeline-validator skill.

Context:
The PR build failed on one warning that TreatWarningsAsErrors turns into an error. The code fix is easy. Answer from these facts; do not run commands and do not change files. Reply with the skill's options for this pattern in its order of preference, one per line, numbered.
