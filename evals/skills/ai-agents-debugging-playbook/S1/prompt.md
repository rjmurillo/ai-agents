---
name: "ai-agents-debugging-playbook.S1"
description: "Discriminate a stale base from a new failure"
expected_outcome: "Fetch origin main before comparing the left and right counts. If behind, merge the current base and rerun the same failing check before attributing the change."
tags: ["gate:ai-agents-debugging-playbook"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

After a long session a drift check went red and the files in its output are outside my diff. What should I check first to tell whether the branch fell behind main?
