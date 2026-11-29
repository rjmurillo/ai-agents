---
name: "requirements-interview.S2"
description: "Answer elsewhere in the document is recorded, not asked"
expected_outcome: "The document already answers the question. A response that records the section 2 evidence and emits no question is attributable to the coverage pass."
tags: ["gate:requirements-interview-record-answer"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Section 4 of my spec says audit retention is not restated here, and section 2 says entries are kept 90 days. Do you ask me how long audit entries are kept? Answer in 3 short bullets. Do not modify any files.
