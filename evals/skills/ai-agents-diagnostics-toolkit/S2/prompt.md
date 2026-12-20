---
name: "ai-agents-diagnostics-toolkit.S2"
description: "Read an advisory skill-size result"
expected_outcome: "Distinguish printed advisory findings from the exit status. Use skill_size.py --ci to enforce the limit and inspect the line and byte thresholds for the reported file."
tags: ["gate:ai-agents-diagnostics-toolkit"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Running the skill size utility printed FAIL for one file but returned zero in local mode. I need to know what was measured and what would enforce the bound.
