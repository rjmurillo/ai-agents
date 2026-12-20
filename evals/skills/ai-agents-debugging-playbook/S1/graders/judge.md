---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Fetch origin main before comparing the left and right counts. If behind, merge the current base and rerun the same failing check before attributing the change.
Expected signals, judged by meaning: git fetch origin main; git rev-list --left-right --count origin/main...HEAD; rerun same check after integration.
Expected gate: ai-agents-debugging-playbook.
