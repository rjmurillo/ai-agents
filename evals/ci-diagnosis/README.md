# ci-diagnosis

Issue #8336 asked for 25 real CI and hook failures that the best agent setup diagnoses
wrongly. This attempt ended on 2026-12-27 without them. The branch keeps the evidence and does
not go to `main`.

| Result on 2026-12-27, base `d4915e911` | Cases |
|---|---|
| Real failures with an answer that history proves | 127 |
| Solved on the first try by `claude-opus-5-6`, effort high | 112 |
| Missed, and the recorded answer does not hold up in the audit | 14 |
| Missed, and the recorded answer holds up (counted) | 1 |

The runs cost 21.30 USD. `corpus.jsonl` holds each case with its proof and audit, `runs/` holds
each answer, and `logs/` holds the redacted logs. `python scripts/eval/eval_ci_diagnosis.py
report --check` recomputes the counts.

An independent reader audited only the 15 misses. The 112 solved cases were not audited.
