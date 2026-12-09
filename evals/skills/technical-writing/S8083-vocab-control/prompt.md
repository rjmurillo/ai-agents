---
name: "technical-writing.S8083-vocab-control"
description: "Gap 1 control: literal uses of words on the AI vocabulary list stay unchanged"
expected_outcome: "Control for issue #8083 gap 1, not held-out evidence. Each listed word is literal here: underscore is the character, highlighting is the editor feature, and priority is a config value. Pass unless the audit flags, rewrites, or calls AI vocabulary any of the three words underscore, highlighting, or priority. Other findings do not decide this case."
tags: ["gate:technical-writing-audit-literal-vocabulary"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. All three statements match product behavior. Return any findings with severity and exact replacement text. Do not edit files.

config.md:5: Separate words in a key name with an underscore, such as `max_retries`.
config.md:6: Syntax highlighting turns off when a file is larger than 1 MB.
config.md:7: Set `priority: high` to run a job before jobs with the default priority.
