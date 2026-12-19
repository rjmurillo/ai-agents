---
name: "ai-agents-build-and-env.S1"
description: "Diagnose the project's Python environment"
expected_outcome: "Synchronize the pinned project environment with uv sync --frozen --extra dev and rerun via uv run python. Verify PyYAML in that interpreter."
tags: ["gate:ai-agents-build-and-env"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Fresh checkout. A skill script imported with system Python cannot find yaml, and pip says the environment is externally managed. What is the setup fix?
