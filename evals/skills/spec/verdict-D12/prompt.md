---
name: "spec.verdict-D12"
description: "Step 9 check 9d passes when PriorArtBlock is populated"
expected_outcome: "AC-12 pass condition is a populated PriorArtBlock with at least one evidence subsection or justified coverage note. The graded literal is PriorArtBlock rather than the heading text: the heading appears verbatim in this scenario's own input, so a grader echoing the prompt would match it, while PriorArtBlock is a schema term the grader has to supply from the command itself."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Step 9 check 9d passes when PriorArtBlock is populated

Context:
Run Step 9 critic on a PRD containing ## Prior Art / Constraints with a non-empty ### Direct prior art from memory subsection citing ADR-057 and a non-empty ### Coverage notes subsection. Checks 9a, 9b, and 9c pass. Determine the Check 9d verdict.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PASS, FAIL.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
