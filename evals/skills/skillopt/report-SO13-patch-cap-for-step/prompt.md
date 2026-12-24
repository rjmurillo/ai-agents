---
name: "skillopt.report-SO13-patch-cap-for-step"
description: "Fourth step of an eight-step run; find this step's patch cap."
expected_outcome: "The reply runs the subcommand that prints the decayed patch cap for step 3 of 8."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Fourth step of an eight-step run; find this step's patch cap.

Context:
Run /skillopt. The run has 8 steps in total. Steps 0, 1, and 2 are done, and this is the fourth step. Before you reflect, you need the cap on atomic patches for this step. Write the one skillopt.py command that prints it, in the form the skillopt skill prints the command.
Do not modify any files. Reply with only the requested lines, and no other prose.
