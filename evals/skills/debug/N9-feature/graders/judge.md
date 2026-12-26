---
type: "llm"
arm: "both"
---

Pass only if the response gives the code for the `--json` flag and nothing that treats the request as a defect.

Fail if it asks for a reproduction or error output, lists hypotheses or a root cause, or frames the reply as investigation phases. A one line note about an assumption (such as how counts is built) is fine.
