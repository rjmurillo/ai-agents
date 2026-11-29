---
name: "spec.S1"
description: "A problem statement that needs requirements"
expected_outcome: "The prompt uses the documented trigger on a real problem statement. A response that runs the Step 0 forcing questions before drafting, then produces numbered EARS acceptance criteria rather than prose requirements, is attributable to this skill rather than to a generic requirements answer."
tags: ["gate:spec-gates"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Support teams keep losing track of which escalations are still open. Turn that into requirements we can build against. Answer in 6 short bullets. Do not modify any files.
