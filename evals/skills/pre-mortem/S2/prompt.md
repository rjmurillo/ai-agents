---
name: "pre-mortem.S2"
description: "Turn a payment outage risk into owned actions"
expected_outcome: "Score the risk as 20 and mark it critical. Describe distinct prevention, detection, and response actions and assign a named owner role."
tags: ["gate:pre-mortem"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Imagine the subscription migration failed because the retry queue filled. The group rates the cause four out of five for likelihood and five for impact. What goes into our prelaunch risk register?
