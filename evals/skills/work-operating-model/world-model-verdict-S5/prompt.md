---
name: "work-operating-model.world-model-verdict-S5"
description: "Conflicting cues resolve via priority order"
expected_outcome: "Paradigm Mapping Contract priority order: highest-fidelity signal first. Caveat: thin senior layer means boundary work is non-negotiable."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Conflicting cues resolve via priority order

Context:
Run the world model diagnostic. Company: payment platform with 10M tx/day high-fidelity transaction logs (signal-fidelity cue) but only three senior engineers (vector-DB cue). Which paradigm wins and why?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): VECTOR_DATABASE, STRUCTURED_ONTOLOGY, SIGNAL_FIDELITY, OTHER.
Use OTHER only if no other label fits.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
