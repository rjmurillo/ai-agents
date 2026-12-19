---
name: "ai-agents-validation-and-qa.S2"
description: "Handle missing gate output in a parser test"
expected_outcome: "Treat the missing signal as UNKNOWN rather than PASS, and add a branch test showing it blocks or raises at the appropriate gate."
tags: ["gate:ai-agents-validation-and-qa"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A new verifier sees no recognized verdict in a tool result. The happy-path tests are green. What does this repo require for that missing-result branch?
