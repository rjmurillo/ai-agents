---
name: "benchmark-models.S1"
description: "Preview adapters without making model calls"
expected_outcome: "Use model_benchmark.py with --models claude,gpt,gemini and --dry-run. Interpret adapter availability, skip unavailable adapters from a later run and do not enable judging without approval."
tags: ["gate:benchmark-models"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

I want the same short prompt benchmarked on Claude, GPT, and Gemini later. How can I see which adapters are ready before spending anything?
