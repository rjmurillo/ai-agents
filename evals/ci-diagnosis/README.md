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

The runs cost 21.30 USD. `corpus.jsonl` holds each case with its proof and audit, and `runs/`
holds each answer. The redacted logs are in commit `8ca30fa6c` (2026-12-28) of this branch, not in
its tip: they quote old line numbers, and the push check for citations reads those as live ones.

To recompute the counts:

```bash
git checkout 8ca30fa6c -- evals/ci-diagnosis/logs
python scripts/eval/eval_ci_diagnosis.py report --check
```

An independent reader audited only the 15 misses. The 112 solved cases were not audited.
