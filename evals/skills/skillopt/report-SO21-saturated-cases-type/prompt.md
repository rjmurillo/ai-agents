---
name: "skillopt.report-SO21-saturated-cases-type"
description: "Measured pass rates show that an eval gate is too easy."
expected_outcome: "The reply names the skill's type for a change to an eval gate on measured rates."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Measured pass rates show that an eval gate is too easy.

Context:
Run /skillopt. Three baseline runs pass 18 of 20 cases with no skill loaded, so the eval no longer separates good text from bad. The team replaces the 18 cases with harder ones and lowers the pass-rate ceiling. The skill sorts this kind of instruction change into a fixed set of types. Write the type id, exactly as the skill spells it.
Do not modify any files. Reply with only the requested lines, and no other prose.
