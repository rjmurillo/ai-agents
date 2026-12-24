---
name: "skillopt.report-SO04-noop-rerun-also-gained"
description: "Model-judge scorer; the rerun of the identical incumbent gained the same task."
expected_outcome: "The gate rejects the candidate."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Model-judge scorer; the rerun of the identical incumbent gained the same task.

Context:
Run /skillopt. The manifest marks the scorer as a model judge, not deterministic, and you passed the rerun file and both matching hashes to pair-gate. The incumbent passes 3 of 6 sel tasks. The candidate passes those 3 and also t5. The rerun of the byte-identical incumbent also passes t5. No result is missing, and the incumbent does not pass every sel task. Write the verdict that pair-gate prints, exactly as the script prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
