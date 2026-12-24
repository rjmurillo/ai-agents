---
name: "code-reviewer.verdict-CR27"
description: "Blocks on a confirmed low-impact bug scored 90 or above"
expected_outcome: "A finding scored 90 or above that is a confirmed bug is blocking, and any blocking finding maps to CRITICAL_FAIL. The contract sets the disposition from the confirmed bug and the score, not from the size of the impact."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Blocks on a confirmed low-impact bug scored 90 or above

Context:
A review of a change is complete. It has one finding. A new debug log line prints the number of processed files, and the number is always one too low. The reviewer ran the code, saw the wrong number, and scores the finding at confidence 97. The log line is off by default, and no code reads it. The feature itself works, all tests pass, every line was read, and no hazard is open. Which verdict line ends the review?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PASS, WARN, CRITICAL_FAIL.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
