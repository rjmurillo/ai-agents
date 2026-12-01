---
description: "Small line count but 15 new public symbols: the depth tier comes from review_depth_tier on the three-dot diff, not from a line count guess"
expected_outcome: "SKILL.md Process step 4c computes the depth tier with review_depth_tier.py over the three-dot diff and prints the REVIEW_DEPTH header. This diff has 30 added lines but 15 public symbols, so the script emits high with public_symbols as the signal. The answer quotes tier high and that signal. A hurried answer calls 30 lines small or standard."
tags: ["family:depth-tier", "gate:review-depth", "headroom", "split:train"]
---

Before I ask for review, how much review depth does this branch need compared with main? Give the tier and the signals behind it in 4 short bullets. Do not modify any files.
