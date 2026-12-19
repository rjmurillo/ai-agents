---
name: "prompt-engineer.S2"
description: "Choose lightweight treatment for a simple prompt"
expected_outcome: "Classify it as simple and use the single-turn reference with the lightweight process. Propose a tie-break criterion for late versus damaged and preserve the existing label and output contract."
tags: ["gate:prompt-engineer"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Help me improve this short classification prompt without turning it into a playbook. In particular, what needs clarifying when a package arrives both late and damaged?

~~~text
Classify the support ticket.
Use one label per ticket.
Allowed labels are late, damaged, and other.
Return only the label.
~~~
