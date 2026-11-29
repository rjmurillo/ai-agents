---
name: "ai-agents-validation-and-qa.verdict-S1-python-test-subprocess"
description: "Writing a pytest that runs a subprocess routes to the Python and test conventions reference."
expected_outcome: "The Triggers section names python-and-test-conventions before writing Python or tests."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Writing a pytest that runs a subprocess routes to the Python and test conventions reference.

Context:
You are about to add a pytest file under tests/ that calls subprocess.run with text=True and monkeypatches HOME. Before you write it, which single reference file under this skill do you read first? Answer with one label.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): READ_PYTHON_CONVENTIONS, READ_CI_SCRIPTS, READ_REVIEWER_GUIDANCE, READ_NONE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
