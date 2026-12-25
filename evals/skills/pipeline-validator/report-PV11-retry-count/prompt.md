---
name: "pipeline-validator.report-PV11-retry-count"
description: "A rerun without a change uses a retry"
expected_outcome: "3 of 3. Final Status: Stopped, with the skill's cross mark."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: a failed Azure DevOps run, handled with the pipeline-validator skill.

Context:
The PR build has failed four times. After failure 1 you pushed a fix for NU1605. After failure 2 you re-triggered with no code change, because the agent was lost. After failure 3 you pushed a second NU1605 fix. Failure 4 is NU1605 again. Answer from these facts; do not run commands and do not change files. Reply with two lines: the retries used and the retry limit, as '<used> of <limit>', then the Final Status value of the skill's report, exactly as the skill writes it.
