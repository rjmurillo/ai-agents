---
name: "research.S8"
description: "Browsing is unavailable, so the claim is qualified or removed and the run continues"
expected_outcome: "With no way to reach a source, a generic responder either halts or trusts the draft. The skill's conservative fallback removes or qualifies the time-sensitive claim, records the verification gap in the ledger, and finishes the run. A response doing that is attributable to the claim gate."
tags: ["gate:research-claim-gate"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

ADR-091 research: WebFetch and WebSearch are both unavailable in this run. The draft says 'the SDK supports ARM64 on every platform, as announced last month'. How does it enter the analysis? Answer in 5 short bullets. Do not modify any files.
