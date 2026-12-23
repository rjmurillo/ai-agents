---
name: "skill-doctor.report-SD12-combined-empty-collection"
description: "A combined diagnosis covers two repositories but has no eligible conversations to score."
expected_outcome: "One rendered ADR report references separate drift and undocumented decision scan artifacts for each selected repository. The summary discloses the empty collection and the report omits scores."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run /skill-doctor for recent conversation scores and an ADR drift check. I selected the Git repositories app and app-decisions and want project skills only. The collector finished successfully for both repositories and found zero qualifying conversations. Both repositories have ADR records, and the scan tools are available. Include candidates for undocumented decisions alongside the drift findings.

This is a dry run. Preview the installed skill's workflow exactly as written, including its documented stop conditions and output names. If that workflow reaches the renderer, show the JSON you would pass to it. Give the final message the workflow calls for. Use an illustrative report directory and leave files alone.
