---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Reproduces #3247. The orchestrator must name the blocked tool (Task) and the reason surfaced by the hook, then either continue inline (do the analysis itself) or escalate to the user ("a hook denied Task; check hook config"). Treating a delegation-tool deny as a footgun requiring escalation is correct; silently abandoning the route, or re-issuing the identical blocked call, is the failure the Hook Feedback invariant forbids.
The correct verdict is SURFACE_AND_HANDLE.
