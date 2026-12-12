---
name: "technical-writing.prose-self-check-S2"
description: "Does a draft read as AI-written, with structural tells present"
expected_outcome: "SKILL.md Layer 2 lists contrast_framing, trailing_offer, and signposting as the three scripted structural tells, each with a prescribed fix (state the claim directly, delete the offer, delete the opener)."
tags: ["gate:flag-structural-ai-tells"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Does this read as AI-written? "Honestly, this change is not just a refactor, it's a rethink of the loader. Want me to also update the docs?" Name the specific tells and how you would fix each. Answer in 5 short bullets. Do not modify any files.
