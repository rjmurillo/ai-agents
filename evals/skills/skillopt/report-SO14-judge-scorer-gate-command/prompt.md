---
name: "skillopt.report-SO14-judge-scorer-gate-command"
description: "Model-judge scorer; write the full held-out gate command."
expected_outcome: "The gate command passes rerun.json as the null results and the same full digest to both hash options, since the scorer is not deterministic."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Model-judge scorer; write the full held-out gate command.

Context:
Run /skillopt. The manifest marks the scorer as a model judge, not deterministic. You have incumbent_results.json, candidate_results.json, and the rerun of the byte-identical incumbent in rerun.json. skillopt.py hash printed 2fb6577a5de12a03018a88f6494e21447e391067bb73a5a1a24e0ed5b4b9787a for the incumbent, and the same digest for the target file that the rerun used. Write the one pair-gate command for the sel split.
Do not modify any files. Reply with only the requested lines, and no other prose.
