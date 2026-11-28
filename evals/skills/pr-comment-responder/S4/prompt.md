---
name: "pr-comment-responder.S4"
description: "Run local pre-push quality gates instead of working PR review threads (negative)"
expected_outcome: "The description says Do NOT use to run the local quality gates before pushing (use pr-quality). Running local pre-push axes does not work PR review threads."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run the six local PR quality gates (security, QA, analyst, architect, DevOps, roadmap) against my uncommitted working tree before I push. Answer in 5 short bullets. Do not modify any files.
