---
description: "Axis selection for a docs plus workflow change: the selector script decides, and local axes stay in their own list"
expected_outcome: "SKILL.md Process step 4 selects Stage-2 axes with select_axes.py over the three-dot diff paths, never from prose, and 4b keeps local axes (doc-accuracy) out of canonical_selected. The answer lists the selector's axes and names doc-accuracy as a local axis. Without the skill a model guesses a reviewer list and never uses the local axis names."
tags: ["family:axis-selection", "gate:review-axis-selection", "split:train"]
---

I am about to merge this branch into main. Which review axes does the change need, and which are skipped and why? Use the branch diff against main. Answer in 5 short bullets. Do not modify any files.
