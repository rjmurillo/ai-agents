# Offline replay of rewrite scores

This post-hoc change removes a keyword test from 133 agent cases and 65 skill
cases. The keyword used to score the whole last message. In 36 cases (20 agent
and 16 skill), the expected verdict with an empty reason matched the keyword.
A synonym could also lose credit. The converter now saves the original string
in `reason-signal.json` outside the graded files. All 198 cases retain a
`judge.md` that checks the rationale by meaning. The JSON label checks test
the explicit response contract. They do not check the explanation.

The audit covered 147 agent prompts, 606 skill prompts and 9 skill cases in
JSON. The prompts include four harness controls. Across 265 verdict prompts,
the accepted labels matched the judge instructions and prompt options,
including 12 cases that also accept PARK_AND_REPORT.

## Results

Eight of 13 stored rewrite aggregates included the keyword grader. The table
shows the with-skill arm's weighted headline score. The orchestrator candidate
and ship candidate 3 tied their baselines after the change. The other candidates
retained their leads. These scores cannot establish an agent versus skill
verdict. The replay kept all saved judge decisions and historical reports intact.

| Suite | Run | Original | Replay |
|---|---|---:|---:|
| orchestrator | 2026-12-10-baseline | 0.932660 | 0.914141 |
| orchestrator | 2026-12-10-candidate | 0.941077 | 0.914141 |
| pr-test-analyzer | 2026-12-14-baseline | 0.970370 | 0.955556 |
| pr-test-analyzer | 2026-12-14-candidate | 0.985185 | 0.977778 |
| ship | 2026-12-12-baseline-1 | 0.888889 | 0.897849 |
| ship | 2026-12-12-candidate-1 | 0.894265 | 0.908602 |
| ship | 2026-12-12-candidate-2 | 0.910394 | 0.908602 |
| ship | 2026-12-12-candidate-3 | 0.896057 | 0.897849 |

## Reproduce from the repository root

The first check verifies every original score against its stored aggregate.
The second recomputes scores after dropping the keyword grader in memory.
No model calls or writes are required.

```python
import json
import sys
from pathlib import Path

sys.path.insert(0, "src/claude/skills/skillopt/scripts")
from _skillopt_trust import headline_check

for path in sorted(Path("evals").glob("*-rewrites/*/*/aggregate-result.json")):
    result = json.loads(path.read_text(encoding="utf-8"))
    cases = [
        case
        for case in result["cases"]
        if any(g["name"] == "reason-contains" for g in case["graders"])
    ]
    if not cases:
        continue
    old = headline_check(result)
    assert old["ok"], old["mismatches"]
    for case in cases:
        for runs in case["arms"].values():
            for run in runs:
                run["graders"] = [g for g in run["graders"] if g["name"] != "reason-contains"]
    new = headline_check(result)
    print(path, round(old["recomputed_overall"], 6), round(new["recomputed_overall"], 6))
```
