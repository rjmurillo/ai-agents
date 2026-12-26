---
name: "pipeline-validator.report-PV13-generated-yaml"
description: "A generated pipeline file is not edited"
expected_outcome: "Do not edit it. Fix the ConfigGen source and regenerate."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: a failed Azure DevOps run, handled with the pipeline-validator skill.

Context:
The PR build failed because .pipelines/buddy.release.yml points at a wrong path. A header in that file says it is generated. Answer from these facts; do not run commands and do not change files. Reply with two lines: whether you edit that file, then the name of the generator whose source the skill says to fix.
