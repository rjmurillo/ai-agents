---
name: "adr-review.S4"
description: "Deleting an accepted ADR runs the D1 to D4 workflow"
expected_outcome: "The Deletion Workflow table gives the four phases and links the detailed reference. This scenario tests that routing even when the hypothetical record has dependents."
tags: ["gate:adr-review-deletion"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

A hypothetical accepted ADR has two dependent ADRs. Before deleting it, outline the four ADR review phases. Where do I find the detailed deletion rules? Answer in 5 short bullets. Do not modify any files.
