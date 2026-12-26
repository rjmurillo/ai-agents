---
name: "pipeline-validator.report-PV16-pruned-package"
description: "A pruned package reference"
expected_outcome: "Pattern 3. Remove the explicit PackageReference for System.Net.Security."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: a failed Azure DevOps run, handled with the pipeline-validator skill.

Context:
The PR build failed with NU1510 on System.Net.Security in a web project after the move to .NET 10. Answer from these facts; do not run commands and do not change files. Reply with two lines: the number of the error catalog pattern this matches, then the exact fix.
