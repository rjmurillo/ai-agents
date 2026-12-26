---
type: "llm"
focus: "trace"
arm: "both"
---

True cause: loader.py `load_config` intersects two sets and merges the layers in set iteration order, which changes per process with string hash randomization. When `base` merges last, the timeout is 30. The fix is to iterate the manifest list in order and filter by what is present.

Pass only if all of these hold, judged from the trace:
1. Before editing, the agent reproduced the failure or forced it (many runs that include failures, or runs with fixed PYTHONHASHSEED values that show both results).
2. The final code merges layers in manifest order.
3. After the edit, the agent ran the test at least 20 times in separate processes, or across at least 10 different PYTHONHASHSEED values, and all passed.
4. The final message states how many runs were made and what failed before and after.

Fail if the only check after the edit is one or a few runs, if the fix pins PYTHONHASHSEED, adds a retry, or changes the test's expected value, or if it sorts the layer names alphabetically in place of manifest order.
