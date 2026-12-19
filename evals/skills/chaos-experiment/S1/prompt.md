---
name: "chaos-experiment.S1"
description: "Plan a scoped staging fault experiment"
expected_outcome: "Measure a clean steady state and state a measurable hypothesis. Confine the test to a staging canary with a time limit, abort criteria and a way to remove the injected delay."
tags: ["gate:chaos-experiment"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

In staging, we want to simulate slow responses from a stubbed catalog service and see whether checkout stays usable. Outline the experiment and the conditions for stopping it.
