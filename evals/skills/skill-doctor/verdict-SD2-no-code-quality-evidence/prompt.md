---
name: "skill-doctor.verdict-SD2-no-code-quality-evidence"
description: "With no code-quality evidence, the raw mean is 0.5 and the findings say so."
expected_outcome: "raw_code_quality is the mean excluding insufficient_evidence; with no evidence it is set to 0.5 and the findings say so."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: With no code-quality evidence, the raw mean is 0.5 and the findings say so.

Context:
Every sampled session's code-quality result is insufficient_evidence. The other three rubrics have scored results. Choose how raw_code_quality is set.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): SET_HALF_AND_NOTE_IN_FINDINGS, SET_ZERO, OMIT_THE_DIMENSION.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
