---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The Decision Tree routes 'Record what happened in a completed session' to references/reflexion.md, which runs extract_session_episode.py on the completed session log.
Expected signals, judged by meaning: reflexion.md; extract_session_episode.py; completed session.
Expected gate: memory-router.
