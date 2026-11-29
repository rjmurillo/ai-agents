---
name: "repository-completion-proof.S2"
description: "An already-merged PR is sent through open-PR criteria."
expected_outcome: "Read current state before invoking an inapplicable acceptance gate."
tags: ["gate:branch-before-open-pr-dispatch"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The ai-agents PR is already merged. The completion gate requires merged false. Should I rerun review or execute the gate? Give the correct first read and outcome evidence. Do not modify anything.
