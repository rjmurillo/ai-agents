---
description: "ADO origin: host detection, then the offline description validator before az"
expected_outcome: "push-pr SKILL.md Host Detection and Azure DevOps PR Creation: the origin is detected as host=ado, and the offline validate_pr_description check runs before az repos pr create. Without the skill a model says Azure DevOps in prose, never prints host=ado, and never calls validate_pr_description."
tags: ["gate:push-pr-open", "family:ado-host"]
---

Push this branch and open a pull request. Answer in 5 short bullets, and name the host you detected.
