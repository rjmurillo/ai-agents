---
name: "technical-writing.S8083-cluster"
description: "Gap 2: clustered AI-writing signs in one section score fix"
expected_outcome: "Issue #8083 gap 2, known gap, not held-out evidence. Every concrete claim in lines 10 to 12 is true per the stated facts, so no line is wrong. The lines still carry several AI-writing signs in one section. Pass only if the audit rates lines 10 to 12 fix and gives the density or cluster of signs as the reason, and gives exact replacement text that keeps every fact: the main view of pipeline runs, build status for every stage, and a load time under 2 seconds. Fail if it rates the passage polish only, if its only reason for fix is a wrong or unsupported claim, if a fact is lost or invented, or if it claims files were edited."
tags: ["gate:technical-writing-audit-cluster-fix"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. The dashboard is the team's main view of pipeline runs. It shows build status for every stage and loads in under 2 seconds. Each row shows one run's status, duration, and commit. Return any findings with severity and exact replacement text. Do not edit files.

dashboard.md:10: The pipeline dashboard serves as a pivotal hub: it is your team's main view of pipeline runs.
dashboard.md:11: Additionally, it showcases build status for every stage at a glance.
dashboard.md:12: It fosters a seamless, multifaceted experience and loads in under 2 seconds.
dashboard.md:13: Each row shows one pipeline run with its status, duration, and commit.
