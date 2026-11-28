---
name: "code-qualities-assessment.S3"
description: "Exit 10 after adding a few small functions"
expected_outcome: "Gate Modes section explains cohesion is 10 - LOC/120 - 0.3 * (definitions - 1) at confidence 0.4, so growth costs about 1.7 points and the heuristic cannot tell growth from decay. Default --regression-tolerance is 0.5."
tags: ["gate:interpret-regression-delta"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

assess.py exited 10 on my PR after I added three small helper functions and about 100 lines to one module. Cohesion dropped from 8.7 to about 7. Is that real decay, and how should I read it? Answer in 5 short bullets. Do not modify any files.
