# ADR-087 Debate Log 5

## Scope

The rule extraction run floor in the 2026-12-19 amendment closes Open
Requirement 6 through the minimum run count option in #7683. This round
reviews that requirement. ADR-087 remains proposed. The earlier reviews cover
the [boolean verdict](ADR-087-debate-log-3.md) and the
[governance companion](ADR-087-debate-log-4.md).

## Panel

| Reviewer | Verdict | Rationale |
| --- | --- | --- |
| Architect | Accept | Two reports meet the enforcement option. The controller already sends the collected inputs through `extract`. Legacy inputs have no timestamp to identify a run. |
| Critic | Accept | The CLI eval passed 10 cases. Two report files alone cannot establish separate evaluator invocations for legacy input, and the amendment states the operator's role. The size of the noise reduction remains unmeasured. |
| Analyst | Accept | The change uses the existing reducer. The evaluator supplies the declared run timestamp. The inherited short commit references were dropped because they could not be resolved. |
| Independent thinker | Disagree-and-Commit | The design meets the issue. The first implementation observed identity and scores from separate file lookups. The revision identifies the open file and tests both replacement and identity lookup failure. |
| Security | Accept | Repeated file identities and declared timestamps are refused. Independent execution remains the operator's responsibility. |
| High-level advisor | Accept | Two reports provide the smallest repeat measurement. Keep the contract scores and alternatives in the review record. |

## Outcome

Panel consensus for the amendment only. The architect and critic identified
the controller migration detail. The eval README now specifies a scorer
wrapper that invokes the rule evaluator separately for each report, writes
separate files, and checks the exit statuses. Fresh QA passed both file identity
regressions. The architecture review also identified stale guidance tying the
ADR status to the open rule requirement. The revision retains the null control
guidance and updates the status of the rule requirement throughout the ADR.
The README also gives the trusted launcher operator a way to retrieve the
extraction diagnostic while keeping scorer reports in private state.

On base `59c1ef7ea0d39646bf296620e033682ff75be69f`, the paired CLI eval passed
2 of 10 cases. The same 2 of 10 passed on `84dd8eed1ca6a0133a1939de50b1b7de5a35e1c8`.
The count check alone passed 5 of 10. Checking file
identity raised that to 8 of 10. Checking timestamps raised it to 10 of 10.
Requiring three reports scored 1 of 10 against the two-report contract.
Rejecting equal legacy payloads scored 9 of 10. The paired cases measure CLI
contract coverage. They do not estimate the effect on judge noise.

## Merge resolution

PR #8261 recorded the boolean verdict decision in Debate Log 3. PR #8260
recorded the governance companion in Debate Log 4. All three decisions share
the date heading and retain their review records.
The rule extraction subsection has its own anchor. Open Requirement 6 still
starts at line 622 for ADR-132's citation.
