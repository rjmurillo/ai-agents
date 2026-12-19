---
name: "ai-agents-build-and-env.S2"
description: "Prove hooks are installed in a new checkout"
expected_outcome: "Install Lefthook via the locked uv environment with --reset-hooks-path and run check-install. Use the env_probe.py smoke command to check the version pin, active shims, and test collection."
tags: ["gate:ai-agents-build-and-env"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

After cloning this repo I can run Python tests, but I need to confirm Git invokes the pinned hook runner. What setup and verification apply?
