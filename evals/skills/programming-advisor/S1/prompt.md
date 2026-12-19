---
name: "programming-advisor.S1"
description: "Reuse internal CSV support first"
expected_outcome: "Check how much of the existing parser meets this need and prefer leverage or a small extension if compatible. Compare real alternatives by setup and maintenance cost before recommending custom work."
tags: ["gate:programming-advisor"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

I need CSV previews in a Python service. A different module in our repo already parses CSV with our dialect and error handling. Help me pick an implementation direction.
