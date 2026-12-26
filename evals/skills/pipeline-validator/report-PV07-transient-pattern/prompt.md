---
name: "pipeline-validator.report-PV07-transient-pattern"
description: "Catalog pattern for a lost agent"
expected_outcome: "Pattern 10, transient. Re-trigger the same pipeline without code changes."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: a failed Azure DevOps run, handled with the pipeline-validator skill.

Context:
Buddy Build failed for the first time. The failed task log says: 'The agent was lost during the job.' No source file, test, or package error appears. Answer from these facts; do not run commands and do not change files. Reply with two lines: the number of the error catalog pattern this matches, then the next action.
