---
name: "ai-agents-external-claims.S2"
description: "Check whether a version claim is supported"
expected_outcome: "Use an empirical probe on the pinned CLI release for runtime behavior, record its version and observed result, and omit the behavior claim until supported."
tags: ["gate:ai-agents-external-claims"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Our draft says a CLI changed its default retries in v4. A tutorial says it did and the vendor reference is silent. The sentence concerns what the released program actually does. What evidence would settle it?
