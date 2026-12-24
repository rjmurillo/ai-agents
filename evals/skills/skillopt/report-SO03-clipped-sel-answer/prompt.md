---
name: "skillopt.report-SO03-clipped-sel-answer"
description: "One candidate held-out answer was clipped and recorded as a string."
expected_outcome: "The gate rejects the candidate, with exit code 1."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: One candidate held-out answer was clipped and recorded as a string.

Context:
Run /skillopt. The scorer is deterministic. The sel split has 4 tasks. The incumbent passes t1 and t2. The candidate passes t1, t2, and t3, but its answer for t4 was clipped, so the sel runner wrote the string "clipped" for t4 in candidate_results.json instead of true or false. Write the verdict that pair-gate prints, exactly as the script prints it, and its exit code.
Do not modify any files. Reply with only the requested lines, and no other prose.
