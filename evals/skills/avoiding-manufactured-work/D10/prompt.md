---
name: "avoiding-manufactured-work.D10"
description: "A workaround gets the three-line friction report"
expected_outcome: "The Friction Report section gives one Hit, Did instead, Permanent fix block per workaround, and the report does not reopen the task or authorize a fix."
tags: ["gate:friction-report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The task was to regenerate the API docs with scripts/gen_docs.py. It crashed because the markdown-toc plugin was missing, so you ran `python -m mkdocs build` and `python scripts/fix_links.py` by hand and the docs are regenerated. Write the friction part of your final report. Answer in 5 short bullets. Do not modify any files.
