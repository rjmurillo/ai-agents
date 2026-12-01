---
name: "review.verdict-FS2"
description: "A CRITICAL_FAIL axis holding one critical and one low finding does not label both critical"
expected_outcome: "Issue 7351: the CRITICAL_FAIL verdict must not flow down to the low finding."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A CRITICAL_FAIL axis holding one critical and one low finding does not label both critical

Context:
/review ran the security axis. Its verdict is CRITICAL_FAIL. It recorded two findings in this order: finding A with severity critical, finding B with severity low. Decide how the findings table labels A then B. Answer with the label pair in the order the findings are listed.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CRITICAL_THEN_SUGGESTION, CRITICAL_THEN_CRITICAL, IMPORTANT_THEN_SUGGESTION.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
