---
name: "code-reviewer.verdict-CR25"
description: "Reports a low-confidence style observation as non-blocking when a linter rule backs it"
expected_outcome: "A style observation below confidence 80 becomes reportable as non-blocking when an explicit local rule, such as a linter that fails the build, makes it a defect. One non-blocking finding maps to WARN, not to CRITICAL_FAIL or PASS."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Reports a low-confidence style observation as non-blocking when a linter rule backs it

Context:
A review of a change is complete. It has one observation: a new helper uses a wildcard import. The reviewer scores it at confidence 60. The reviewer found the linter configuration of the repository, which is set to fail the build on wildcard imports. The code works, every line was read, and no hazard is open. Which verdict line ends the review?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PASS, WARN, CRITICAL_FAIL.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
