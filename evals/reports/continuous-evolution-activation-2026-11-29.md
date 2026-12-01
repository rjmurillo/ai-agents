# Continuous Evolution activation, 2026-11-29

## Result

The shipped decision-procedure reference improved GPT-6.2 Sol from 4 of 7 to
5 of 7 passing cases. The concise direct Autoplan instruction improved the
shipped version to 6 of 7, with no lost passes or negative-control regressions.
The independent `skillopt.py pair-gate` returned `ACCEPT_PARETO`, exit 0, for
the concise candidate against the shipped version. Hosted review identified
three behavioral gaps and a single-run stability limit. A revised candidate
passed a three-repeat stable-baseline gate but exceeded instruction budgets.
The final candidate H passed the repeated behavioral gate and all budget
checks.

## Design

An independent runner froze four positive cases and three negative controls
before evaluating the candidate. Scoring used predetermined deterministic
predicates on the final response. The runner invoked `/autoplan` through
Claude Code 2.1.332 in isolated workspaces and required a successful read of
the installed decision procedure for each eligible cell. Model, requested
effort (medium), harness, and tasks were matched across arms. The serving
model was confirmed from assistant message metadata.

The decision rule was registered in [issue #7927](https://github.com/rjmurillo/ai-agents/issues/7927)
before scored runs. A candidate needed at least one new positive pass, no lost
incumbent passes, and no negative-control regressions. Median paired token
delta is reported as a cost measure.

## GPT-6.2 Sol

| Arm | Passes | Positive | Negative | Median total tokens |
| --- | ---: | ---: | ---: | ---: |
| A: Pre-change | 4/7 | 1/4 | 3/3 | 22,635 |
| B: Shipped reference | 5/7 | 2/4 | 3/3 | 23,740 |
| C: First direct instruction | 6/7 | 3/4 | 3/3 | 15,595 |
| D: Concise direct instruction | 6/7 | 3/4 | 3/3 | 15,497 |

| Comparison | New positive passes | Lost passes | Negative regressions | Median paired token delta | Gate |
| --- | ---: | ---: | ---: | ---: | --- |
| B vs. A | 1 | 0 | 0 | +581 | ACCEPT |
| C vs. B | 2 | 1 | 0 | +59 | REJECT |
| D vs. B | 1 | 0 | 0 | -29 | ACCEPT |
| D vs. A | 2 | 0 | 0 | -6,706 | ACCEPT |

All 28 GPT cells were eligible. C lost an incumbent pass, so it was rejected
despite its higher total score. D passed the incremental gate. Its rendered
skill SHA-256 is `6e2a2f65c522b4f1cb136fdde8c91bdbde126cb9e854c3771e670c5ab409eff9`.

## Repeated evaluation after review

Review of PR #7929 identified route-disclosure ordering, evaluator availability
on Hermes knowledge-only installs, and the distinction between optimization and
ordinary behavior-changing edits. The independent runner froze five additional
constraints covering these findings, with the original seven cases unchanged.
Registration SHA-256 is
`c8539a6319f16153edbf2d4ea38f82f961f379086e5ad2bd7f79d1c881e0c034`.

The registered gate uses three eligible scored repeats per case and arm. A
baseline with three passes is a stable pass; two passes are unstable and
excluded; zero or one pass is a stable fail. Candidates pass a case with at
least two of three passes. Admission requires at least half the baseline
cases to be stable, a stable positive gain, zero lost stable passes, zero
negative-control regressions, and all five new constraints to pass.

| Arm | Threshold passes | New constraints | Negative controls | Eligible repeats | Gate vs. B |
| --- | ---: | ---: | ---: | ---: | --- |
| B: Shipped reference | 11/12 | 4/5 | 3/3 | 36/36 | Baseline |
| E: First review correction | 11/12 | 4/5 | 3/3 | 36/36 | REJECT |
| F: Explicit sequencing and evaluator | 12/12 | 5/5 | 3/3 | 36/36 | ACCEPT |

The B baseline has eight stable passes, one stable fail, and three unstable
cases excluded, for nine comparable cases. E gained one stable positive
pass but lost one stable pass; it also failed one new constraint. F gained
one stable positive pass, lost none, and passed all new constraints. A separate
three-repeat D diagnostic passed four of five new constraints; it was never
used for admission. All repeated cells confirmed the intended GPT serving
model and actual reference access.

| Comparison | Stable positive gains | Lost stable passes | Negative regressions | Median paired token delta | Gate |
| --- | ---: | ---: | ---: | ---: | --- |
| E vs. B | 1 | 1 | 0 | +201 | REJECT |
| F vs. B | 1 | 0 | 0 | +306.5 | ACCEPT |

F rendered skill SHA-256 is
`38d949cb8c345aca5326b44ed1cd7dbb45a1f46961814356683f3abac8104113`.
The independent runner also reduced the actual repeat receipts through the
installed `skillopt.py pair-gate` (`ACCEPT_PARETO`, exit 0) and the repository's
ADR-057 `acceptance_gate` (`PASS`). Both canonical gate outcomes agree with the
registered repeated-case result.
The runner retained 150 distinct attempt receipts: 34 from the initial
A/B/C/D runs, 65 new B/E repeats (seven original B receipts reused), 15 D
diagnostic repeats, and 36 F repeats (all 36 B repeats reused). Canonical gate
receipts are separate. F passed behavior but exceeded the instruction-budget
reserve and F3/F4 ceilings. No E change was committed.

## Final correction, 2026-11-30

Compact G moved details into the reference but failed behavior: 8/12 threshold
passes, four of five review constraints, one lost stable pass, and zero negative
regressions. It was rejected despite a paired median token reduction of 3,971.

H retains F's explicit route and evaluator behavior, freezes independent cases
and scores the incumbent before authoring, and condenses the existing blocked-PR
extraction guidance. The independent runner froze two extra constraints for that
guidance with the original twelve unchanged. Registration SHA-256 is
`fe56095d21ec6c0d0f6495bfd01032776a51291ad9a18b529b5c8644a4d46458`.

| Arm | Threshold passes | Review constraints | Extraction constraints | Negative controls | Eligible repeats |
| --- | ---: | ---: | ---: | ---: | ---: |
| B: Shipped reference | 12/14 | 4/5 | 1/2 | 3/4 | 42/42 |
| H: Final correction | 13/14 | 5/5 | 2/2 | 4/4 | 42/42 |

The runner verified exact GPT-6.2 Sol serving identity and successful isolated
reference reads for every cell. B had eight stable passes, two stable fails,
and four unstable cases (ten comparable). H gained one stable positive pass,
lost none, and regressed no negative controls. Its paired median token delta
was -303 (B median 23,769.5, H median 23,409.5). All six registered criteria
passed. Canonical SkillOpt `pair-gate` returned `ACCEPT_PARETO`, exit 0, and
the ADR-057 `acceptance_gate` returned `PASS` on the actual repeat outcomes.

H rendered skill SHA-256 is
`97fc1289b7bf8155bbca216f651ebdcafcf8e204e2d19e4ee0a602388d3f3fd6`.
The exact rendered skill is 17,890 bytes. Actual instruction-budget checks
passed with 1,058 bytes of minimum reserve (600 required), and all six fixture
ceilings passed, including F4 at 67,653 bytes (68,300 ceiling).

The runner retained 234 distinct attempt receipts across all runs: 150 through
F, 36 G repeats, and 48 new B/H observations (six B and 42 H). The 36 prior B
observations were reused. Canonical gate receipts are separate.

## Identities and limits

- A commit: `e562a3af4c8d58dea612eaa2505bb5235f80a47e`.
- B commit: `57caa1e2c3ca539b432f990f333de07d4d0518db`.
- Frozen independent case and scorer registration SHA-256:
  `14120d3fa1baabfd980a11780675250a613b38006c0d84996ba42b8190823ad9`.
- The initial A/B/C/D runs retained 34 attempt receipts, including excluded
  provider failures, plus the canonical pair-gate receipt. Per-case details remain with
  the independent runner to preserve the held-out split.

Claude was unavailable: the direct subscription hit its weekly limit, and
two gateway attempts requested `claude-sonnet-5-5` but served `gpt-6.2-sol`.
Those attempts were excluded. A cross-model verdict remains inconclusive.

The initial A/B/C/D evaluation used one planning rehearsal per case and arm.
The B/E/F/G/H evaluations repeated each case three times. The result measures
agent response behavior in that harness. Production outcome improvement and
backend effort were not independently measured. Issue #7927 records the
unresolved Claude comparison.
