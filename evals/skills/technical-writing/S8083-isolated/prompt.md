---
name: "technical-writing.S8083-isolated"
description: "Gap 2 control: one isolated sign in a clean page stays polish"
expected_outcome: "Control for issue #8083 gap 2, not held-out evidence. Only line 4 carries a sign (sentence-opening Additionally). Pass only if the audit reports line 4 at polish severity with exact replacement text that keeps the 7-day retention fact, and reports no fix finding and no cluster finding anywhere. Another polish finding on a different line does not fail the case. Fail if it scores the page or any line fix."
tags: ["gate:technical-writing-audit-isolated-polish"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. Exports are CSV files. The service keeps each export for 7 days. Return any findings with severity and exact replacement text. Do not edit files.

export.md:2: Select **Export** to download the current report as a CSV file.
export.md:3: The file name includes the report name and the export date.
export.md:4: Additionally, the service keeps each export for 7 days.
export.md:5: To download an earlier export, open **History** and select the file.
