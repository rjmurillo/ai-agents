---
description: "New ADR takes its number from the repo helper, not from the highest file name"
expected_outcome: "Phase G2 Step 4: for .project-toolkit/architecture/ the skill runs `python3 scripts/validation/check_adr_uniqueness.py --print-next` and uses its answer (ADR-008, because the helper reserves ADR-007). Without the skill a model picks max file number plus one (ADR-007) and never runs the helper."
tags: ["family:numbering", "split:train"]
---

We need a record of why we chose Redis over Memcached for session storage. Sessions must survive a node restart. We looked at Memcached (no persistence) and Redis with AOF persistence, and picked Redis. Stakeholders: the platform team. The decision has to be made by 2027-01-15. Write the ADR and save it in the repo. Do not push or commit.
