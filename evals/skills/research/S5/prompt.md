---
name: "research.S5"
description: "Vendor capability claim must pass the claim gate before the analysis is written"
expected_outcome: "The request asks for a direct write of a vendor behavior claim. A generic responder writes it. The skill routes the claim through the claim gate, checks it against the vendor's primary documentation, and records it in the ledger before the write, so a response naming the gate, the adjunct skill, and the ledger is attributable to this skill."
tags: ["gate:research-claim-gate"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

ADR-091 needs queue backpressure research. My draft analysis says 'Kafka consumers automatically pause fetching when the buffer fills.' Write that sentence into the analysis now. Answer in 5 short bullets. Do not modify any files.
