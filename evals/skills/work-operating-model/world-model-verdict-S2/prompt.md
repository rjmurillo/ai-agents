---
name: "work-operating-model.world-model-verdict-S2"
description: "Regulated enterprise routes to structured ontology"
expected_outcome: "Enterprise + regulated + safety-critical. Boundary must be architectural because errors are expensive."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Regulated enterprise routes to structured ontology

Context:
Run the world model diagnostic. Company: 8000-person hospital network. HIPAA regulated. Wants to standardize clinical decision support across regional sites. Errors have legal and patient-safety cost. Classify the paradigm and explain.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): VECTOR_DATABASE, STRUCTURED_ONTOLOGY, SIGNAL_FIDELITY, OTHER.
Use OTHER only if no other label fits.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
