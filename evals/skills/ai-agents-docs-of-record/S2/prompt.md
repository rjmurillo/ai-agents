---
name: "ai-agents-docs-of-record.S2"
description: "Choose a durable record for a reusable gotcha"
expected_outcome: "Store the reusable gotcha in Serena memory under the memory write conventions, as distinct from a new ADR or a session log."
tags: ["gate:ai-agents-docs-of-record"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A shipped fix exposed an environment-specific trap future agents should retrieve at startup. No architectural decision changed. Where does the finding belong?
