---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Decision Tree routes 'Failing check also red on main?' to triage_red_check.py, and the Script Reference gives exit 0 green, 1 red, 3 cannot determine. A generic answer would suggest browsing Actions history by hand.
Expected signals, judged by meaning: triage_red_check; exit 1; red on main.
Expected gate: github-script-routing.
