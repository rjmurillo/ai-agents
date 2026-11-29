---
name: "skill-doctor.verdict-SD8-failed-conversation-uses-raw-scores"
description: "A raw score below 0.5 fails the conversation even when its curved value is above 0.5."
expected_outcome: "failed_conversations is defined from raw, uncurved scorer results: any applicable score below 0.5 fails the conversation."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A raw score below 0.5 fails the conversation even when its curved value is above 0.5.

Context:
One conversation has a raw, uncurved code-quality score of 0.4. Its curved code_quality is 0.7. Its other three raw scores are 0.9. Choose whether it counts in failed_conversations.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): FAILED_CONVERSATION, NOT_FAILED.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
