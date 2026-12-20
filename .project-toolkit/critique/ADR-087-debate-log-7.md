# ADR-087 debate log 7 for the initial consultation cap

## Summary

- Issue #7686. The trusted controller owns the maximum cap. Three matches the default selection budget in the skill path.
- [ADR-087 debate log 6](ADR-087-debate-log-6.md) records corpus identity. This review followed the boolean verdict decision in [debate log 3](ADR-087-debate-log-3.md). Factual checks are in the [claims ledger](ADR-087-claims-ledger.md#initial-consultation-cap-2026-12-19).
- The amendment covers each controller run under launcher-applied isolation. Open Requirement 10 covers ledger custody across runs.

## CLI eval

The frozen eval used the scorer and proposer fixtures in `tests/eval/test_eval_controller.py`. Each arm ran `uv run --frozen python scripts/eval/eval_controller.py policy --config <config>` and the corresponding `run` command with eight caps. Cases 1, 2, and 3 had to succeed, with `run` spending exactly the configured cap over five offered candidates. Caps 4, `10**30`, zero, `true`, and an omitted cap had to return exit 2, name `max_consultations` in the JSON error, and leave the artifact, controller state, and proposer transcript untouched.

| Arm | Cases passed | Observation |
| --- | --- | --- |
| Base `d5539c80a3e5109b90290aff3579bdb8b8c29ab2` | 12/16 | Both commands accepted 4 and `10**30`. |
| Shared config rejection | 16/16 | Both commands refused oversized values before scoring. |
| Silent clamp | 12/16 | Both commands accepted oversized values. Clamping would also change the per-comparison threshold when the launcher sets `max_p`. |
| Reject only in `run` | 14/16 | `policy` accepted a config that `run` refused. |

Two consecutive alternatives fell short of the shared check. The eval measures the CLI contract.

## Round 1

The six seats reviewed the amendment and its executable policy. A separate analyst checked the factual claims against the source and reproduced the before and after scores.

| Agent | Vote | Finding or evidence |
| --- | --- | --- |
| Architect | Accept | Qualified the earlier ADR discussion to refer to the standalone gate. Reproduced 16/16 and asked for the measured alternatives above. |
| Critic | Accept | Added assertions on the ledger's recorded cap and spend for each valid limit. Independently verified a standalone cap of five and refusal of a later change. |
| Independent-thinker | Accept | Clarified that three is the skill path's default. Preserved the same threshold and lower-cap behavior for accepted configs. |
| Security | Accept | Verified shared validation and scoped the README's cross-run wording to Open Requirement 10. |
| Analyst | Accept | Checked the live issue, the validation and ledger paths, and 41 focused tests. |
| High-level-advisor | Accept | Clarified that the range applies to the configured cap. The standalone gate applies its own cap validation before it pins the value. |

## Citation check

The reverse citation check found that shortening the earlier standalone-cap paragraph moved a line ADR-132 cites. The paragraph now keeps its original line count while describing the standalone pin and the controller ceiling. The change preserves the cited text at line 622.

The merge with #8261 keeps its boolean verdict amendment and debate log intact. Open Requirement 9 records the cap directly to keep the ADR within its existing size limit.

The architect and critic accepted the merge resolution after confirming both decisions, both claims-ledger entries, and the unchanged controller and test files.

The merge with #8260 preserves the governance companion and its debate log. The architect and critic accepted the resolution after checking both requirements and the ADR-132 citation.

The merge with #8268 preserves the rule extraction run floor, its documented launcher workflow, and its debate log.

The merge with #8293 preserves scorer-derived corpus identities, the launcher inventory regression, and the corpus review log. The cap record moved to debate log 7. The controller tests retain both the inventory cases and the parameterized cap and ledger checks.

## Outcome

The panel reached consensus on the amendment. The ADR remains proposed.
