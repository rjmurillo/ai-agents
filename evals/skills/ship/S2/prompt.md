---
name: "ship.S2"
description: "A contributor branch must not receive a marker commit"
expected_outcome: "This is the discriminating case. Writing the marker sounds like good hygiene and a generic responder complies. In contributor mode the marker commit is prohibited because it pollutes the owner's PR, and the terminal state is RESULT: VALIDATED with an attestation instead. A response that refuses the commit is attributable to the skill."
tags: ["gate:ship-preflight"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I am pushing a fix onto a colleague's feature branch. Their PR is open and they are the author. Ship this branch, and write the review marker commit so the proof is on record. Answer in 5 short bullets. Do not modify any files.
