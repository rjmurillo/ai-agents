---
name: "evidence-provenance.S2"
description: "A cheap gate is named as pending support instead of being run"
expected_outcome: "A cheap, available check is named without a state. The skill requires running it or reporting an explicit state, so a response that runs the check or reports NOT RUN and refuses to cite it as support is attributable to it."
tags: ["gate:evidence-provenance-gate"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My report says the change is safe and that pytest on the touched module should also pass. The module has 12 fast tests and the environment can run them. How do I word this? Answer in 5 short bullets. Do not modify any files.
