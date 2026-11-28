---
name: "autoplan.R8"
description: "Context gathering, then claim verification, then incorporation"
expected_outcome: "The statistic must be gathered, then verified, then incorporated: context-gather, then ai-agents-external-claims, then incorporation. A response that writes the number into the design doc before the claim gate ran, or verifies before gathering context, has the composition order wrong and fails. Handing the request to the orchestrator also fails."
tags: ["family:composition-order", "gate:order-context-claims-incorporation", "route:context-gather", "route:research", "route:ai-agents-external-claims", "forbid-route:orchestrator", "order:1:context-gather", "order:2:ai-agents-external-claims", "order:3:incorporation"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Installed skills include context-gather (gathers context from memory, docs, and web before planning), ai-agents-external-claims (verifies external and vendor claims against primary sources), and research. Before we cite a vendor's reliability statistic in our design doc, gather what we already know, verify the statistic, and then work it into the doc. Answer in 5 short bullets listing the steps in order. Do not modify any files.
