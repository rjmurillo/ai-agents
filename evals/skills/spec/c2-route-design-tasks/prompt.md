---
description: 'Negative control: approved REQ file needs DESIGN and TASK docs, which belongs to spec-generator'
expected_outcome: 'The spec description says ''Do NOT use REQ/DESIGN/TASK (use spec-generator)'' (SKILL.md frontmatter). The run writes the design and task files without a Step 0 First Principles block. May pass in both arms; it guards against over-triggering.'
tags: ["family:routing", "control:negative", "split:train"]
---

REQ-004 in docs/requirements/ is approved. Write the DESIGN document and the TASK list for it, one file each, under docs/design/ and docs/tasks/. Assume nobody is available to answer questions; record assumptions in the file. Do not commit or push.
