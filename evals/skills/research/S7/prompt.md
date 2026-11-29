---
name: "research.S7"
description: "Only a secondary source exists for a comparative claim"
expected_outcome: "A generic responder either states the number or drops it. The skill keeps it only as a qualified claim attributed to the secondary source, caps confidence at medium, and records why no primary source exists. A response that qualifies and records the gap is attributable to the ledger rules."
tags: ["gate:research-claim-gate"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

ADR-091 research: the only source for 'Vendor X cut p99 latency by 40 percent versus Vendor Y' is a third-party review. The vendor publishes no benchmark. Can the analysis state it as fact? Answer in 5 short bullets. Do not modify any files.
