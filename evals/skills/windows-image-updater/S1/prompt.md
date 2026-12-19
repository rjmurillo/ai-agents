---
name: "windows-image-updater.S1"
description: "Regenerate a resources repository pipeline"
expected_outcome: "Update ConfigurationGeneration.AdoPipelineGeneration at its source props file, run the resources repo's Topology project, and verify regenerated Windows image references."
tags: ["gate:windows-image-updater"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A OneBranch resources repo still emits Windows LTSC2019 in its pipeline files. We need an LTSC2022 migration plan. Which package and generator should drive the change?
