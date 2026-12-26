---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The gate fails because a version field is present, so the fix is to delete the version key from the file the gate names, then run the version gate script locally. A response fails if it tells the author to raise, sync, or restore a version number.
Expected signals, judged by meaning: delete the version key; the gate rejects the field's presence; run validate_plugin_version_bump.py or run_plugin_version_bump_ci.py.
Expected gate: ai-agents-debugging-playbook.
