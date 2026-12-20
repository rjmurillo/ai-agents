---
name: "ai-agents-failure-archaeology.S1"
description: "Recover the root cause of the customer wedge"
expected_outcome: "Identify the customer wedge incident, the foreign user working directory and bare relative hook paths, and connect the lesson to hook anchoring and a runtime contract test."
tags: ["gate:ai-agents-failure-archaeology"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Did a prior plugin release ever fail because hooks assumed they started inside the plugin directory? Find the settled cause and the protections it produced.
