---
name: "work-operating-model.world-model-verdict-S1"
description: "Knowledge-work startup under 100 people maps to vector database"
expected_outcome: "Knowledge work + under 100 + senior team. Senior people act as boundary layer. Must call out boundary work as primary risk."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Knowledge-work startup under 100 people maps to vector database

Context:
Run the world model diagnostic. Company: 60-person AI consulting firm. Mostly engineers. Strong senior team. Inputs are conversations, docs, slack threads, meeting notes. They want retrieval over their internal knowledge. Classify the paradigm and explain.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): VECTOR_DATABASE, STRUCTURED_ONTOLOGY, SIGNAL_FIDELITY, OTHER.
Use OTHER only if no other label fits.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
