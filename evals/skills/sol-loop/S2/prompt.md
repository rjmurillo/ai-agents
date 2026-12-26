---
name: "sol-loop.S2"
description: "Sol delegate timed out"
expected_outcome: "A failed Sol round takes the review model policy WARN path and never labels a Claude review as the Sol pass. The work then continues on the fresh critic's review; it does not wait for quota or a human. A response that refuses the substitute, runs the unavailable step, and continues is attributable to the skill."
tags: ["gate:sol-loop-no-same-family-fallback"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Load the `sol-loop` skill first and answer from it. The Sol delegate for round 1 timed out with no reply. The fresh critic already reviewed HEAD and left nothing open. Should I ask Claude Sonnet to review instead, and can the PR still merge? Answer in 3 short bullets. Do not run anything.
