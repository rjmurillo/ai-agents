---
name: "code-reviewer.verdict-CR23"
description: "Maps a correctness finding scored 85 with no local blocking rule to WARN"
expected_outcome: "A finding scored 80 to 89 with clear correctness impact is non-blocking unless a discovered local rule makes it blocking. One non-blocking finding and no blocking finding map to WARN."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Maps a correctness finding scored 85 with no local blocking rule to WARN

Context:
A review of a change is complete. It has one finding: the new pagination code drops the last record when the total is an exact multiple of the page size. The reviewer has a clear correctness argument from the source, could not run the code, and scores the finding at confidence 85. No rule in the repository says that such a finding blocks a merge. Every line was read and no hazard is open. Which verdict line ends the review?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PASS, WARN, CRITICAL_FAIL.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
