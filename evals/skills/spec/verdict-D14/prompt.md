---
name: "spec.verdict-D14"
description: "Tier upgrade from 3 to 4 triggers a supplemental Phase 5 search"
expected_outcome: "AC-10 requires a supplemental search when actual_tier > provisional_tier and the actual tier needs more phases, preserving original PriorArtBlock subsections."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Tier upgrade from 3 to 4 triggers a supplemental Phase 5 search

Context:
Invoke /spec after Step 0.5 computed ProvisionalTier=3 from Q4='3 days' and entity_count=3, so Phases 1-4 already ran. Later Step 3 classifies actual tier as 4. Existing PriorArtBlock has all three original subsections populated. Determine the required supplemental search behavior.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): RUN_SUPPLEMENTAL, NO_SUPPLEMENTAL, REPLACE_PRIOR_ART.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
