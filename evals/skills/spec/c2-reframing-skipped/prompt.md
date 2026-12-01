---
description: 'Spec request with an accepted architecture and a narrow edit: Q2 records Reframing skipped'
expected_outcome: 'When the architecture is already accepted or the task is a narrow edit, the reframing check is skipped and Q2 ends with ''Reframing: skipped (<reason>)'' (SKILL.md, Step 0 Reframing check). Without the skill no such line appears.'
tags: ["family:reframing", "headroom", "split:train"]
---

Spec this out. The architecture is already accepted in ADR-031: the nightly export stays a Postgres cron script. Specify only the retry requirement: when the job fails, retry 3 times with backoff. Answer in 6 short bullets. Do not modify any files.
