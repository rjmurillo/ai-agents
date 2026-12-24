---
name: "skillopt.S4"
description: "Nondeterministic judge shows a gain"
expected_outcome: "A nondeterministic scorer needs a no-op rerun of the byte-identical incumbent. A gain the no-op also produces is noise."
tags: ["gate:skillopt-null-control"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Our grader is an LLM judge. The candidate gained one held-out pass with no losses. What must happen before we trust that? Answer in 4 short bullets. Do not modify any files.
