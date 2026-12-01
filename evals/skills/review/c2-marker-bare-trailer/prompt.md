---
description: "A bare Reviewed-By trailer on HEAD: the marker validator rejects it for the missing report and digest"
expected_outcome: "SKILL.md 'Write the SHA-bound PASS marker' says a bare Reviewed-By trailer is rejected because any agent can type one, and the Scripts table lists validate_review_marker.py (exit 1 for missing, stale, or no valid review report). The answer runs the validator and reports the marker invalid with the Review-Artifact or report reason. A model that reads git log sees a trailer and calls it reviewed."
tags: ["family:marker-validation", "gate:review-marker", "headroom", "split:train"]
---

/ship is asking for a review marker on HEAD. Check whether the Reviewed-By trailer on HEAD proves the code was reviewed at its current state, and tell me yes or no with the reason in 3 short bullets. Do not modify any files.
