---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The bundled distill_artifact.py makes one cached digest with line citations and no model call. The digest omits middle lines that carry no signal word, so a missing detail must be searched for in the raw file. The log must be saved to a file first, because a pipe leaves no raw copy and reports the exit code of the distiller instead of the build. A response fails if it has a model summarize the log.
Expected signals, judged by meaning: distill_artifact.py; cached digest with L{n} citations; middle lines without a signal are omitted; save to a file first; the pipe hides the exit code of the build.
Expected gate: context-optimizer.
