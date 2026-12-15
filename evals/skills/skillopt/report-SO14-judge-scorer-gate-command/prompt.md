---
name: "skillopt.report-SO14-judge-scorer-gate-command"
description: "Model-judge scorer; write the full held-out gate command."
expected_outcome: "The gate command passes the rerun results file and both hashes, since the scorer is not deterministic."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Model-judge scorer; write the full held-out gate command.

Context:
Run /skillopt. The manifest marks the scorer as a model judge, not deterministic. You have incumbent_results.json, candidate_results.json, and the rerun of the byte-identical incumbent in rerun.json. The incumbent hash is aaa111 and the rerun file hash is aaa111. Write the one pair-gate command for the sel split.
Do not modify any files. Reply with only the requested lines, and no other prose.
