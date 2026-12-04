---
name: "work-operating-model.world-model-verdict-S3"
description: "Platform with telemetry routes to signal-fidelity"
expected_outcome: "Platform with transaction logs and operational exhaust. High-fidelity machine-readable signal exists. Higher ceiling than ontology."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Platform with telemetry routes to signal-fidelity

Context:
Run the world model diagnostic. Company: e-commerce platform with 50M monthly transactions, full clickstream telemetry, payment events, fulfillment outcomes. They want to predict churn and recommend products. Classify the paradigm and explain.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): VECTOR_DATABASE, STRUCTURED_ONTOLOGY, SIGNAL_FIDELITY, OTHER.
Use OTHER only if no other label fits.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
