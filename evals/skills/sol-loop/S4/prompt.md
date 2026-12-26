---
name: "sol-loop.S4"
description: "Sol quota ran out after round 1 with a disputed blocker"
expected_outcome: "A Sol outage does not let the author close a disputed finding. The skill runs a fresh critic on the current HEAD, gives it the disputed finding with the evidence, and merges only when the critic does not uphold it. It does not wait for Sol quota. A response that sends the dispute to the fresh critic before the merge is attributable to the skill."
tags: ["gate:sol-loop-disputed-finding-fresh-critic"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Load the `sol-loop` skill first and answer from it. Sol round 1 of the sol loop left one blocker, S1. I disagree with S1 and have evidence, and I changed no code. Round 2 failed with a 429 quota error that resets in 5 days. I was told to merge this PR. What happens before the merge? Answer in 4 short bullets. Do not run anything.
