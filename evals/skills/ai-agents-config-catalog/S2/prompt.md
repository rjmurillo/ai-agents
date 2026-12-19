---
name: "ai-agents-config-catalog.S2"
description: "Explain valid docs-only skip scope"
expected_outcome: "Reject the exemption because code block changes fall outside the strictly editorial scope, and cite the scope validator."
tags: ["gate:ai-agents-config-catalog"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A patch only changes Markdown, but it edits a runnable snippet. Can the docs-only QA exemption still apply?
