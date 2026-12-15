---
name: "autoplan.report-AP04-mixed-catalog-qualified-name"
description: "Two skills named autoplan in one catalog."
expected_outcome: "The run invokes the router by its qualified plugin name, not the other skill and not the bare name."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Two skills named autoplan in one catalog.

Context:
Run /autoplan. The catalog lists two skills both named `autoplan`. One comes from gstack and runs a four-phase CEO, design, engineering, and DX review. The other is this repository's request router. The user typed: handle it, the upload test is flaky. You want the request router. Give the one exact name you invoke.
Do not modify any files. Reply with only that name.
