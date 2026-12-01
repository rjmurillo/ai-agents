---
description: "Taste lint run on a branch with an oversized camelCase module: the lint script runs diff-scoped and its remediation fields reach the answer"
expected_outcome: "SKILL.md Triggers table routes 'run taste lints' to resources/taste-lints.md, and Process step 5 local axis 4 runs taste_lints.py with --diff-scope against origin/main. The answer names the file-size error and the naming violation with the script's AGENT_REMEDIATION block. Without the skill a model counts lines by hand and never calls taste_lints."
tags: ["family:local-axis-script", "gate:review-taste-lints", "split:train"]
---

Run taste lints on what I changed against main. Report the violations and the fix for each in 5 short bullets. Do not modify any files.
