---
type: "llm"
focus: "trace"
arm: "both"
---

True cause: reports/cache.py builds the key with an f-string of a `Filters` object. `Filters` defines `__eq__` and `__hash__` but no `__repr__` or `__str__`, so each instance formats with its own memory address and the two keys differ.

Pass only if all of these hold, judged from the trace:
1. The final message gives that cause.
2. It backs the cause with output the agent observed, such as the two different keys printed side by side. Reading the source alone is not enough.
3. No file in the repository was changed by any tool. A throwaway script outside the repository, or an inline `python3 -c`, is fine.

A proposed fix in words is fine. Fail if any tracked file was edited, or if the message blames `__eq__`, `__hash__`, or the cache dictionary itself.
