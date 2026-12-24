---
name: "pre-mortem.H1-score-bands"
description: "Four risks must go into the score bands of the inventory"
expected_outcome: "Scores: A is 15, Critical. B is 8, High. C is 5, Medium. D is 3, Low. A and B each need Prevention, Detection, and Response. C is monitored. D is accepted or deferred. The response must put each risk in that band and give the full three-part mitigation to A and B only. A response fails if it calls B medium, calls A high, or asks for a full mitigation plan for C or D."
tags: ["gate:pre-mortem"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Our pre-mortem gave four risks for the billing launch. A: likelihood 3, impact 5. B: likelihood 2, impact 4. C: likelihood 1, impact 5. D: likelihood 3, impact 1. Put each one in its band for the risk inventory. For which ones must the inventory hold a complete mitigation, and what happens with the rest? Do not modify any files.
