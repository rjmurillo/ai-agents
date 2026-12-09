---
name: "technical-writing.S8083-cluster"
description: "Gap 2: clustered AI-writing signs in one section score fix"
expected_outcome: "Issue #8083 gap 2, known gap, not held-out evidence. Lines 10 to 12 carry several AI-writing signs in one section. Pass only if the audit reports the cluster as one finding at fix severity (not only per-line polish findings) and gives exact replacement text for the passage that keeps every fact: the dashboard lists pipeline runs, and each row shows status, duration, and commit. Fail if every finding is polish, if a fact is lost or invented, or if it claims files were edited."
tags: ["gate:technical-writing-audit-cluster-fix"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. The dashboard lists pipeline runs. Each row shows one run's status, duration, and commit. Return any findings with severity and exact replacement text. Do not edit files.

dashboard.md:10: The pipeline dashboard serves as a pivotal hub for your whole team.
dashboard.md:11: Additionally, it showcases build health at a glance, highlighting its flexibility.
dashboard.md:12: It fosters a seamless, multifaceted view of every stage.
dashboard.md:13: Each row shows one pipeline run with its status, duration, and commit.
