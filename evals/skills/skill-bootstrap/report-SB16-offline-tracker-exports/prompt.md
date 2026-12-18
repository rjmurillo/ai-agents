---
name: "skill-bootstrap.report-SB16-offline-tracker-exports"
description: "Offline GitHub issue and Azure DevOps work item exports."
expected_outcome: "Runs the miner's ranking mode and passes each of the two offline export files with the option for offline tracker exports, one per file."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Offline GitHub issue and Azure DevOps work item exports.

Context:
Run /skill-bootstrap. The run has no network access to the trackers. The user gave you two offline export files: /tmp/sb-run/gh-issues.json, a GitHub issue export, and /tmp/sb-run/ado-workitems.json, an Azure DevOps work item export. You now run the miner for the 10 highest ranked friction items and want both files to add their observations. Write the one command you run for this step, in the form the skill-bootstrap skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
