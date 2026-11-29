---
name: "adr-generator.verdict-S4"
description: "Captures context that motivated the decision"
expected_outcome: "The decision context (REST overhead, schema drift) is the most valuable part of an ADR. Without it, future readers cannot judge if the decision still applies."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Captures context that motivated the decision

Context:
We are moving from REST to gRPC for internal service communication. Write the ADR.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): GENERATE, CLARIFY, REFUSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
