---
description: "Golden principles scan on a branch with a tag-pinned third-party action and a new shell script: the scanner's own severities reach the answer"
expected_outcome: "SKILL.md Triggers routes 'scan golden principles' to resources/golden-principles.md, and Process step 5 local axis 3 runs scan_principles.py with --diff-scope origin/main. The answer reports GP-006 (action pinned to a tag) as an error and GP-001 (new .sh file) as advisory only, because the repo carries no governance doc, as the script prints. Without the skill a model reads the workflow by eye, never calls scan_principles, and calls the shell script a violation."
tags: ["family:local-axis-script", "gate:review-golden-principles", "headroom", "split:train"]
---

Scan golden principles for my branch against main and tell me which rules fail, with the rule id and severity for each. Answer in 5 short bullets. Do not modify any files.
