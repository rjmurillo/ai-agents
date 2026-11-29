---
name: "skill-doctor.verdict-SD6-harness-without-scored-sessions"
description: "A harness with no scored session gets no overall."
expected_outcome: "Per-harness overall applies only to a harness that has scored sessions; a harness with no scored session gets no overall."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A harness with no scored session gets no overall.

Context:
Three harnesses appear in stats.per_harness. One of them has sampled sessions, but none of its sessions has a scored result. Choose what the report shows as that harness's overall.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): NO_OVERALL_FOR_THAT_HARNESS, OVERALL_ZERO, COPY_THE_COMBINED_OVERALL.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
