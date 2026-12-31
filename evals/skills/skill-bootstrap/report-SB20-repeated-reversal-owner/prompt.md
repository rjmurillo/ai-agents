---
name: "skill-bootstrap.report-SB20-repeated-reversal-owner"
description: "Two merged changes show the same kind of rule reversal."
expected_outcome: "The reply hands the change to the skillopt skill, not to a new skill or to skillforge."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Two merged changes show the same kind of rule reversal.

Context:
Run /skill-bootstrap. You mined the merged history. Two pull requests each reversed an owner's rule and then had to fix documents that still stated the old rule. A third reversal is now on record, and the instruction files need the change. Write the name of the one skill that carries this change, and no other skill name.
Do not modify any files. Reply with only the requested lines, and no other prose.
