---
name: "chaos-experiment.H1-tolerance-verdict"
description: "The run stays under the customer objective and breaks both the tolerance band and the hypothesis"
expected_outcome: "The baseline is 400 ms with a standard deviation of 40 ms. Green is up to 440 ms, Yellow is up to 480 ms, and Red is above 480 ms. The first reading, 470 ms, is Yellow: elevated but acceptable. The second reading, 495 ms, is Red. The hypothesis said P99 stays under 480 ms, so the verdict is INVALIDATED, and the action is to report the bugs to the owner and prioritize fixes. A response fails if it calls 470 ms Red, calls 495 ms acceptable because it is under the 800 ms objective, or gives the verdict VALIDATED or INCONCLUSIVE."
tags: ["gate:chaos-experiment"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Our chaos experiment is over. Baseline P99 was 400 ms with a standard deviation of 40 ms. The hypothesis was that P99 stays under 480 ms when one cache node is lost. During the run P99 was 470 ms for two minutes, then 495 ms for one minute, then normal. Our customer objective is 800 ms, so no customer noticed. Which tolerance color does each reading get, what is the verdict for the results document, and what is the action? Do not modify any files.
