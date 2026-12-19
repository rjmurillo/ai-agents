---
name: "slo-designer.S1"
description: "Derive a request error budget"
expected_outcome: "Define successful eligible requests divided by total eligible requests, specify the 30-day target, and calculate an allowance of 1,000 failures at that volume."
tags: ["gate:slo-designer"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The product team wants 99.9% successful requests over a rolling 30 days, with about one million eligible calls. Help translate that into something the on-call team can measure.
