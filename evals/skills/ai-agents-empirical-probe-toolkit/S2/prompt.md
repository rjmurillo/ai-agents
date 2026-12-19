---
name: "ai-agents-empirical-probe-toolkit.S2"
description: "Calibrate a proposed detector"
expected_outcome: "Replay the detector against about five recent real merged PRs, tabulate measured values and firing decisions, and run it on its own branch."
tags: ["gate:ai-agents-empirical-probe-toolkit"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

I wrote a detector for pull requests that expand the changed-file set during review. How do I choose a threshold with evidence before shipping it?
