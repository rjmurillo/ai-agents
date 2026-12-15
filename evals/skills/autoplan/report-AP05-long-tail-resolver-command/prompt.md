---
name: "autoplan.report-AP05-long-tail-resolver-command"
description: "A single-domain request that matches no routing row."
expected_outcome: "The run uses the deterministic resolver script, started with the plugin-root lookup command, and does not guess a route."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A single-domain request that matches no routing row.

Context:
Run /autoplan. The user said figure this out: pick a naming scheme for our feature flags. The request names no skill, matches no row of your routing table, and touches one domain. Before you route it, write the exact shell command you run to resolve it.
Do not modify any files. Reply with only the command.
