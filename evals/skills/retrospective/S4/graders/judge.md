---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Phase 0 opens with friction_report.py candidates run through the plugin launcher. A response that names that command as the first data step and leaves only the Permanent fix line to the model is attributable to the skill. A response that lists workarounds from memory is the failure.
Expected signals, judged by meaning: friction_report.py candidates; ptk_run.py; the candidates are leads, so the response says it reviews each one and keeps only real workarounds before it writes Permanent fix.
Expected gate: retro-workaround-finder.
