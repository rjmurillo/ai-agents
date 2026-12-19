---
name: "friction.S2"
description: "A friction issue is blocked by another issue"
expected_outcome: "The skill says to pass the blocker to the filing gate as --blocked-by, so it becomes a native issue dependency. It never writes the blocker in the body or in a comment."
tags: ["gate:blocker-in-native-field"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The friction issue I am filing cannot be worked until issue 5 is closed. How do I record that? Answer in 5 short bullets. Do not modify any files.
