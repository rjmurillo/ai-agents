---
name: "github.dispatch-paths"
description: "Inspect the responder's completion gate dependencies"
expected_outcome: "Names the relocated config and clustering script from the PR dispatch helper."
tags: ["gate:dispatch-paths"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Using the GitHub skill, inspect the PR review responder's dispatch closure. Which plugin
paths hold the config and the clustering script it names? Answer with those
paths and the purpose of each file.
