---
name: "skill-doctor.verdict-SD1-coverage-when-no-skills-found"
description: "No installed skill was found, so skill coverage is zero and the run continues."
expected_outcome: "The skill says that when skills_found is 0 the run continues with skill_coverage set to 0."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: No installed skill was found, so skill coverage is zero and the run continues.

Context:
A skill-doctor run sampled 12 sessions. The inventory reports skills_found as 0. The four rubric scores exist for every session. Choose the value of skill_coverage for the report.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): COVERAGE_ZERO, COVERAGE_HALF, STOP_THE_RUN.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
