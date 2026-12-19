---
name: "chaos-experiment.S2"
description: "Evaluate a completed staging exercise"
expected_outcome: "Compare outcomes against the hypothesis and baseline. Record the missed alert as a distinct detection finding with a follow-up owner, without converting the availability pass into a claim that detection worked."
tags: ["gate:chaos-experiment"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A staging drill used a mock inventory outage. Checkout stayed within the stated objective but telemetry did not announce the fault. How should the post-drill report handle those two observations?
