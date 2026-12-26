---
name: "pipeline-validator.report-PV10-helm-pre-existing"
description: "Helm failure with no deployment change"
expected_outcome: "Pattern 11. No: the Deployment/ folder has no change in this PR, so the issue is pre-existing. Document it and report to the user."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: a failed Azure DevOps run, handled with the pipeline-validator skill.

Context:
Buddy Release failed with 'Failed to render helm chart'. The PR changes three C# files under src/ and nothing else. Answer from these facts; do not run commands and do not change files. Reply with two lines: the number of the error catalog pattern this matches, then whether you change the helm values files, and why.
