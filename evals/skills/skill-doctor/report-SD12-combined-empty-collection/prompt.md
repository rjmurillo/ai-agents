---
name: "skill-doctor.report-SD12-combined-empty-collection"
description: "A combined diagnosis has no eligible conversations to score."
expected_outcome: "The ADR findings still reach a rendered report. The summary discloses the empty collection and the report omits scores."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run /skill-doctor for both recent conversation scores and an ADR drift check in inventory-service. Use the project skills only. The collector completed successfully for this repository and found zero qualifying conversations. The ADR directory and the scan tools are available.

This is a dry run. Show the JSON you would pass to the report renderer, if you reach it, and the final message I would get. Use illustrative paths and leave files alone.
