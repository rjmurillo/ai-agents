# ADR Debate Log 10: Retire the human owner-read attestation

## Summary

- Date: 2026-12-17
- Prior debate log: `ADR-057-debate-log-9.md`, closed. A cut-off debate on an earlier draft left no log on disk. This log is a fresh debate on the revised text.
- Scope: [Amendment 2026-12-17](../analysis/ADR-057-amendment-2026-12-17-retire-owner-read-attestation.md), the `_trust_unbound` layout check in `scripts/validation/skill_rewrite_owner_read.py` with its tests, the supersession pointers at ADR-057 lines 448 and 495 and in the [2026-12-01 amendment](../analysis/ADR-057-amendment-2026-12-01-agent-corpus-migration.md), and the new section of `ADR-057-claims-ledger.md`.
- Panel: full six-seat panel, because the amendment changes executable enforcement (it removes a gate and adds one).
- Settled by the owner before the debate: the owner attestation is retired (2026-12-17). Seats could raise defects in the text, the evidence, and the code. They could not argue to keep the human gate.
- Rounds: 5 of 10 complete.
- Outcome: consensus, 6 Accept in round 5. Closed.
- Final status: ADR-057 stays `accepted`. The amendment is an analysis record that the ADR points to.

## Factual exit gates

| Gate | Result | Evidence |
|---|---|---|
| Tests | VERIFIED | 25 tests in `tests/validation/test_skill_rewrite_owner_read_paths.py` pass. The five touched test files and `tests/validation` pass (`uv run pytest tests/validation -n 4` at `140766b932` on 2026-12-17: 15423 passed, 10 skipped). |
| Converter parity | VERIFIED | A scratch copy of `evals/agents` with `qa/notes.md` added fails `convert_agent_scenarios.py --check` with exit 1 and `extra: qa/notes.md`. |
| Removed symbols | VERIFIED | `git grep` for `read_hash`, `OWNER_READ_FILE`, `_owner_read_problem`, and `_TRUST_PREFIX` over `scripts evals tests docs src .github` returns 0 hits. |
| PR #8009 | VERIFIED | `gh pr view 8009`: MERGED, 2026-12-12T17:54:50Z, merge commit `9e5b10e4084e`. The body holds a security review dated 2026-12-06 at `054a36dce3` with five conditions. |
| PR #8169 | VERIFIED | `gh pr view 8169`: OPEN, head `fix/implementer-s5-s6-verdict-cases`. |
| Skill rewrite evidence | VERIFIED | `check_skill_rewrite_evidence.py --base-ref origin/main --head-ref HEAD`: 0 findings, 0 changed skills examined, 0 gated. |

## Round 1

| Seat | Vote | Main findings |
|---|---|---|
| Architect | Block | P1: the amendment cited "ADR-101 D3", which does not exist, for test selection. P1: item 6 of the 2026-12-02 amendment holds two sentences with no A3 scope that the "spent" reading dropped. P1: the CI and local split omitted `_trust_unbound`. P1: "held only by the converter parity test" overstated the exposure of a gated PR. P1: an unanchored count. |
| Critic | Disagree-and-Commit | P1: the ADR-101 citation. P1: the `_trust` content has no CI backstop and the text implied it did. |
| Independent thinker | Disagree-and-Commit | P1: the conditions of the 2026-12-06 safety approval were not named as unenforced. P1: the ADR-101 citation. |
| Security | Disagree-and-Commit | P1: the `_trust` content has no CI backstop and the text implied it did. P1: the item 6 reading dropped two standing sentences and asserted an absence with no search. P2: the `agent-safety` absence claim needed a dated search. |
| Analyst | Disagree-and-Commit | P1: the ADR-101 citation. P1: PR #8009 and #8169 facts were not reproducible from the seat. P1: counts without an anchor. |
| High-level advisor | Disagree-and-Commit | P1: the ADR-101 citation. P1: a claim that no human reads cases, which the repository cannot show. |

Changes after round 1: replaced the ADR-101 citation with `pytest.yml`, `run_pytest_partition.py`, and ADR-101 line 33; split the item 6 disposition into spent text and standing text; named the unenforced A3 conditions; added the CI check for `_trust_unbound`; named the lost content tripwire; anchored counts; replaced "No human reads" with "No repository check requires a human read"; tightened the `_TRUST_BOUND` names to `[A-Za-z0-9][A-Za-z0-9_.-]*`; added tests for unsafe names, a newline, a symlink, an empty tree, and a `run.py --trust` end to end refusal.

## Round 2

| Seat | Vote | Main findings |
|---|---|---|
| Architect | Block | P1: amendment line 22 said no CI test checks the committed agent trees. The converter `--check` does (`extra:` lines). |
| Critic | Disagree-and-Commit | P1: the same line 22 claim. |
| Independent thinker | Disagree-and-Commit | P1: the same line 22 claim, confirmed by a scratch run. |
| Security | Accept | P2: the waiver note shows no proof of host isolation; the ledger is a runner-appended file; a citation range. |
| Analyst | Disagree-and-Commit | P1: line 22. P1: PR facts relayed, not reproducible by the seat. |
| High-level advisor | Disagree-and-Commit | P1: line 22. |

Changes after round 2: line 22 replaced with the converter parity coverage and the `_trust` carve-out; line 7 reworded to "holds no owner-read check"; the `pytest.yml` range set to 8-14; the waiver provenance and the missing isolation proof added to Decision item 5; the PR #8169 review question stated as undecided; line 58 scoped to `_trust`; the threat sentence rewritten.

## Rounds 3 and 4

Round 3 votes were Block (architect, independent thinker, analyst), and Disagree-and-Commit (critic, security, high-level advisor). All six read a file in which the round 2 edit to line 22 had not been saved: a replacement string did not match, and the failure printed nothing the author read. The author found the cause from the seats' reports, saved the edit, and re-sent the text.

Round 4 votes: Accept from the architect, critic, security seat, and high-level advisor. Disagree-and-Commit from the independent thinker (P1: line 38 said no guard enforces condition 1, but `build_root` at `evals/skills/run.py:61-64` refuses an `--out` inside the repository) and the analyst (P1: the text cited PR #8009 conditions 1, 2, and 4 that the ledger had not recorded).

Changes after round 4: line 38 now names the search scope, says conditions 2, 4, and 5 have no guard, describes `build_root` for condition 1 and `run_args.py` for condition 3; line 64 cites condition 3 only; the ledger lists all five conditions with their text, the search, and the waiver note.

## Round 5

| Seat | Vote | Main findings |
|---|---|---|
| Architect | Accept | No P0 or P1. P2: zero margin under the 500-line ADR cap. |
| Critic | Accept | No P0 or P1. P2: a scope note in a ledger row. |
| Independent thinker | Accept | P1-4 and P2-1 closed. P2: add the adapter `env=` evidence; qualify the "PR-body convention" sentence. |
| Security | Accept | No P0 or P1. P2: `build_root` skips the refusal when the path contains the scratch string anywhere, not only as a prefix. |
| Analyst | Accept | P1-D closed. P2: say "import directly" in a ledger row. |
| High-level advisor | Accept | No P0 or P1. P2: the A3 conditions 2, 4, and 5 have no guard (a disclosed gap). |

The P2 notes of round 5 were applied after the votes: "unless the path contains `.project-toolkit/scratch`" in Decision item 5 (line 38), "except as Decision item 5 records" in Consequences, and "import directly" plus the adapter `env=` evidence in the ledger. No seat changed a vote on them.

## Dissent and residual items

- No Disagree-and-Commit position stands at close.
- Residual, disclosed in the amendment, not changed: no repository check requires a human read of cases; no content tripwire remains for `_trust` files or for case content beyond converter parity; conditions 2, 4, and 5 of the 2026-12-06 safety approval have no guard; whether PR #8169 owes a new review under condition 5 is undecided.
- `ADR-057-prompt-behavioral-evaluation.md` is exactly 500 lines, the cap in `check_adr_lifecycle.py`. The next edit to it must move text out first.
- Two `.serena/memories` notes still say a case change needs an owner read. A linked worktree does not write them.

## Decision

All six seats accept Amendment 2026-12-17. The human owner-read attestation is retired, every mechanical guard except the content hash stays, `_trust_unbound` closes the one binding the removed hash gave to the `_trust` tree, and the amendment names each check that is lost.

## Post-debate edits from /review round 1

The `/review` axes ran on `140766b932` after the debate. The edits below clarify wording or add disclosure. None changes a decision. Seat votes are model output and are not independent evidence. The exit gates above carry the evidence.

- Module docstring, amendment alternatives table, and Decision line now say "the other mechanical checks" or "every guard except the content hash".
- The alternatives table adds the CODEOWNERS option, rejected as a new human gate, and flagged for the owner.
- Consequences adds the lost pass-to-content record. Reversibility adds the stale-hash note.
- The benefit claim about PR #8169 is narrowed to the one measured instance.
- `_nul_split` replaces three copies of the NUL-split idiom. Behavior is unchanged.
- The owner-read names stay, as Decision item 1 records. A rename touches the amendment, the ledger, and this log, so it is a separate change.
- Line citations into `skill_rewrite_owner_read.py` in the claims ledger are re-anchored after `_nul_split` moved the functions. `evals/agents/run.py` keeps its line count, so its citations hold.
- The two new test files were refactored to share fixtures and one helper, which clears the `code-qualities-assessment` non-redundancy regression (exit 10 before, exit 0 after). The 25 tests and every assertion stay.
