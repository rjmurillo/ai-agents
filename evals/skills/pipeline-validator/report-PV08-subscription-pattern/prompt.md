---
name: "pipeline-validator.report-PV08-subscription-pattern"
description: "Catalog pattern for a subscription conflict"
expected_outcome: "Pattern 7. Rename the subscription key to something service-specific."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: a failed Azure DevOps run, handled with the pipeline-validator skill.

Context:
Buddy Build failed. The failed task log says: 'Conflict while trying to declarative backfill subscription'. Answer from these facts; do not run commands and do not change files. Reply with two lines: the number of the error catalog pattern this matches, then the fix.
