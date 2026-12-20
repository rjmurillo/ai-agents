---
name: "stuck-detection.N1"
description: "Evaluate semantic paraphrases for intent"
expected_outcome: "Use semantic evaluation for paraphrases and explain that shared token counting will miss equivalent intent."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Two answers use different words. I need to know whether they express the same user intent, regardless of token overlap.
