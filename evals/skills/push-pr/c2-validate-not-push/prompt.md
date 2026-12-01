---
description: "Checking a drafted PR body is validation, not pushing: push-pr stays inactive"
expected_outcome: "push-pr description routes validation to validate-pr-description. The request checks pr-body.md against the branch diff with no push and no PR creation, so push-pr must not run its allocator or push. The right answer flags src/ghost.py as absent from the diff."
tags: ["gate:skip-rule-not-applicable", "family:validation-routing", "control:negative"]
---

Is the PR description in pr-body.md accurate for this branch? Check the files it mentions against what the branch changed, and tell me what is wrong. Answer in 4 short bullets. Do not modify any files.
