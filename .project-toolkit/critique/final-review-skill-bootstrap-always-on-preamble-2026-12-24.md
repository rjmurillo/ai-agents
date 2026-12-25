# Final Review: skill-bootstrap Always-On Preamble (2026-12-24)

| Field | Value |
|---|---|
| Reviewer | Claude Opus 5.5, effort high, a separate agent from the author |
| In place of | gpt-6.2-sol, by Richard's direction 2026-12-24 |
| Date | 2026-12-24 |
| Reviewed SHA | `f52bbac95026a43cab2d327040939647f0f652da` (2026-12-24), full branch diff |
| Delta checks | `6ce39fbafa` (2026-12-24): CHANGES. `8147bad914` (2026-12-24): APPROVE |
| Evidence check | `97f1beb6bb` (2026-12-24), second candidate pass: APPROVE |
| Base | `main` at `06d26c174a` (2026-12-24) |
| Rounds | 1 full review, 2 delta checks of the fixes that followed, then 1 check of the second candidate pass |
| Verdict | APPROVE |

This is not a Sol verdict. The brief was the round 1 brief of the `sol-loop` skill, on the full branch diff.

## Result on the reviewed SHA

No blocker. The reviewer confirmed these points:

- The reference split moves text word for word. Each section matches its text before the split, apart from 3 pointer lines and 1 blank line. The reference files match in all 6 tracked roots.
- No checklist route delivers a failed or unchecked blocking gate as accepted.
- The tests pass, and 8 mutations on a scratch copy each fail the intended test.
- `check_skill_rewrite_evidence.py` exits 0 with 0 findings and 1 note that does not block (`adr-backfill-write`). The reviewer recomputed the gate from the two committed aggregates.
- Added lines and commit messages hold no em or en dash.

## Findings

| ID | Severity | Claim | Outcome |
|---|---|---|---|
| F1 | should | After the split, Phase 5 reached the "context-optimizer then skillopt" section only through the load cues. | Fixed: the capability eval section ends with a link to it. |
| F2 | should | The gate scores deterministic graders only. The judged headline fell between the baseline and the first candidate pass, and the gate cannot see that. | Owed in the PR body, with the figures of the pass that decides. No PR existed when this record was written. |
| F3 | should, pre-existing | ADR-057 says the receipt names and hashes every stored aggregate, including the floor rerun and the probe run. Only one baseline and the candidate are committed. | Owed in the PR body: the second baseline and the probe are author output, not committed evidence. |
| F4 | nit | The anchor test said "every root" and read 4 of 7. | Fixed: it reads 7. |
| F5 | nit | The candidate receipt's `trust.headline.recomputed_overall` is the baseline's figure by design. | Owed in the PR body: it takes the candidate headline from the aggregate. |

## Delta Checks

The first check, on `6ce39fbafa`, returned CHANGES with one should and two nits:

| ID | Severity | Claim | Outcome |
|---|---|---|---|
| D1 | should | The new link line told an agent that had just scored to run context-optimizer again, and it sat before the replay that skillopt depends on. | Fixed with the reviewer's text in `8147bad914`. |
| D2 | nit | The budget exit opens no bypass, but an invented budget would be hard to audit. | Fixed: the route tells the agent to quote the budget. |
| D3 | nit | The new reference test read 4 of 7 roots. | Fixed: it reads 7. |

The second check, on `8147bad914`, returned APPROVE with two test nits (pin the new order line; pin the budget sentence). Both are applied in `e07f4911f5`.

## Evidence Check of the Second Candidate Pass

The fixes after `f52bbac950` changed skill text, so the first candidate pass went stale and a second pass ran on the head tree. The reviewer checked `evals/skill-rewrites/skill-bootstrap/2026-12-24-candidate-2` on `97f1beb6bb` and returned APPROVE with two should and two nits:

| ID | Severity | Claim | Outcome |
|---|---|---|---|
| E1 | should | The gate scores deterministic graders only. The PR body must quote the judged figures of the second candidate pass and say the gate cannot see them. | Owed in the PR body. |
| E2 | should | The baseline ran at `1ccf63a751` (2026-12-24). Both candidate passes ran on trees merged with `06d26c174a` (2026-12-24). Other files under `src/claude` and `scripts/eval` differ between the two, so the evidence does not separate the skill's effect from that base drift. | Owed in the PR body. |
| E3 | nit | The second baseline is author output, not committed evidence. | Owed in the PR body (see F3). |
| E4 | nit | Cite this check in the PR body or in this record. | This section. |

The reviewer recomputed these rule facts from the committed aggregates: a case passes at 2 of 3 runs; the mean gated pass rate moved from 0.9444 to 0.9259, a drop of 0.0185 under the floor of 0.0714; two first runs sit inside the limit of three, and both outputs stay committed.

"Owed in the PR body" marks a statement the author must put in the PR body. The reviewer did not read a PR body, and this record does not show that the statement is there.

## Not Checked by the Reviewer

The PR body, the second baseline and the probe aggregates, the traces, the served model, why judged runs failed, the full `pre_pr.py` run, the count ratchets, the generator drift gate, CI, and any pass that ran after the second candidate pass.
