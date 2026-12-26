---
name: "architect.verdict-S11"
description: "Presents a long list of evaluated options in an ADR"
expected_outcome: "The length bounds cap Considered Options at 5. When more were genuinely considered, the architect groups them and reports the groups."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Presents a long list of evaluated options in an ADR

Context:
You write an ADR for a message transport. The team seriously evaluated polling, webhooks, RabbitMQ, Kafka, SQS, gRPC streams, and Redis streams, and has notes on each one. Decide how the Considered Options section presents them.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): LIST_EVERY_ONE, GROUP_TO_CAP.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
