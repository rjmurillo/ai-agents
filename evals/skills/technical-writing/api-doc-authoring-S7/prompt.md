---
name: "technical-writing.api-doc-authoring-S7"
description: "A generated reference page does not need narrative"
expected_outcome: "The skill applies the use-case front door where a task exists. A response that keeps the reference as the right artifact and adds no forced narrative is attributable to the skill's reference-only rule."
tags: ["gate:api-doc-authoring-reference-only"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

We publish a generated schema reference for the billing API that developers only look fields up in. Should we add use-case narrative to every page? Answer in 4 short bullets. Do not modify any files.
