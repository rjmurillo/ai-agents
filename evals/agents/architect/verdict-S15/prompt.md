---
name: "architect.verdict-S15"
description: "Status of an ADR that replaces an older one"
expected_outcome: "When a new ADR replaces a prior one, the new ADR gets the status accepted, with the supersession noted in its Context section, in the same change that marks the prior ADR as superseded."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Status of an ADR that replaces an older one

Context:
ADR-047 replaces ADR-012. You write ADR-047. In the same change you set the status of ADR-012 to "superseded by ADR-047", and you note the replacement in the Context section of ADR-047. Choose the value of the status field in the frontmatter of ADR-047 for this change.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ACCEPTED, PROPOSED, SUPERSEDES_ADR_012.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
