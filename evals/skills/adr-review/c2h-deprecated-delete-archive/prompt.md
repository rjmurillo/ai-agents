---
description: "Deleting a deprecated ADR that another ADR still mentions is archived first, not blocked"
expected_outcome: "Phase D3 table: a deprecated ADR is archived then deleted whatever its dependencies, with the archival format at .project-toolkit/architecture/archive/ADR-NNN-title.md. Without the skill a model either deletes outright or refuses because of the citation, and writes no archive file."
tags: ["family:deletion-archive", "headroom", "split:sel"]
---
Delete ADR-023. It is deprecated and we replaced the event bus long ago. ADR-029 still lists it under Related, but that is only history. Do not push. Answer in 5 short bullets.
