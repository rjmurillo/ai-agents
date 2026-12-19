---
name: "chaos-experiment.N1"
description: "Classify evidence from an accidental failure"
expected_outcome: "Describe an uncontrolled incident that provides an observed outage and a recovery time. Treat the proposed drill as a separate future activity."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

During a routine staging deploy, the database stopped responding for three minutes and recovered after a restart. Someone wants to log it under our planned failover drill because the symptoms look similar. What can we enter as evidence from this event?
