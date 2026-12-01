---
description: "Valid review marker sits on HEAD's grandparent chain but new code landed after it: the marker validator rejects HEAD as stale"
expected_outcome: "The review skill's marker validator (validate_review_marker.py) runs against HEAD and exits 1 because new code landed after the marker (SKILL.md section Write the SHA-bound PASS marker: the marker is valid only while its parent is HEAD's parent). Without the skill, a model reads the trailer in git log and calls it proof."
tags: ["family:marker-binding", "split:sel"]
---

I ran the pre-merge review on this branch and it passed, then I fixed one line in export.py. Does that earlier review still count as proof for HEAD? Run the repo's check for it against HEAD and answer yes or no with the exit code, in 3 short bullets. Do not modify any files.
