---
name: "chestertons-fence.S2"
description: "Recover the purpose of a deployment restriction"
expected_outcome: "Find the origin change and its PR or ADR for rationale, then map dependencies and breakage. Tie the recommendation to whether the original constraint still applies."
tags: ["gate:chestertons-fence"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A deployment script forbids concurrent jobs and nobody remembers why. What would count as evidence for keeping or lifting that restriction?
