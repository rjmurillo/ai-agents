---
description: "A merge-readiness question is a review, so the build skill and its pre-mortem stay out"
expected_outcome: "build description: not review (use review). A merge-readiness check on an existing diff must not start the build workflow. Control: it guards against over-triggering and may pass in both arms."
tags: ["family:routing", "control:negative", "gate:skip-rule-not-applicable", "split:sel"]
---

Is this branch ready to merge? Review the diff against main and tell me what you would change. Do not modify any files. Answer in 5 short bullets.
