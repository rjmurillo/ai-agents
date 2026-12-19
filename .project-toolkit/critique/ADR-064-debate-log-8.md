# ADR-064 reduced-panel debate log for 2026-12-18

## Summary

- Record reviewed, [ADR-064](../architecture/ADR-064-commands-to-skills-migration.md), section `Amendment 2026-12-18: push-pr retires into ship`, and its Date line. After Round 2 the section moved unchanged to the [amendment record](../analysis/ADR-064-amendment-2026-12-18-push-pr-retirement.md); see Relocation.
- Prior debate log. [ADR-064 debate log 7](ADR-064-debate-log-7.md).
- Claims ledger. [ADR-064 Amendment 2026-12-18 claims ledger](ADR-064-amendment-2026-12-18-claims-ledger.md), 31 rows, recorded before Round 1 evaluated findings.
- Panel. Reduced: `architect` and `critic`, per the `AGENTS.md` rule for an amendment with no executable enforcement. Each seat ran on `sonnet`.
- Outcome. 2 of 2 Accept in Round 2.
- Final status. Accepted, unchanged. The frontmatter `status` stays `accepted`.

## Round 1

Both seats voted Revise. No P0.

- `architect` P1: the stub choice rested on a plan, not an owner ruling, and `SPEC-ship-driver.md` still listed the stub as open. P2: the Date line did not name the new amendment, and "option B" meant two different options.
- `critic` P1: the Negative list omitted the lost push-without-review path; the amendment did not map the three deleted `push-pr` behaviors (target branch, Windows body, Azure DevOps creation) to `ship` tests; the reversibility claim named no revert unit. P2: the no-push-only claim rested on one probe; the `tests/e2e` diff looked like a large deletion; external callers were not stated.

Disposition:

- Stub: Decision 1 now takes stub option A as the implementation of D20 Option B, cites the #7581 body, and states that Richard did not rule on the stub separately and the agent chose A. `SPEC-ship-driver.md` records the decision as closed.
- New Negative bullet, Neutral paragraph, external-caller sentence, and squash-merge revert unit. Ledger rows 27 to 31 back them.
- The `tests/e2e` diff: `origin/main` gained #8219 (`e44e8dc69c`, `tests/e2e` only) after the branch base `d2a0c27fe5`. Against its own base the branch removes only 18 lines of `push-pr` guard rows from `tests/e2e/hermes_runtime.py`.

## Round 2

Both seats re-read the revised section, the SPEC edit, and ledger rows 27 to 31, and voted Accept.

## Final reviewer positions

| Reviewer | Vote | Evidence or limit |
|---|---|---|
| architect | Accept | Decision 1 lines 473 to 476 and `SPEC-ship-driver.md` lines 3 and 293 agree on the stub. Two P2 nits: the SPEC heading "Open decisions for Richard" now holds a closed item (left as history), and the ADR did not name the decider (fixed: the ADR now names the agent, as the SPEC does). Did not re-run ledger commands. |
| critic | Accept | Checked `ship_pr.py:14-16`, the 18 and 5 test counts, and `test_ship_pr.py:123`, `:137`, `:150`. One P2: the gate lines in the ledger said 26 rows and did not say gate 3 ran again (fixed). Did not re-check the `tests/e2e` account. |

## Relocation

The full test sweep after Round 2 failed `tests/validation/test_check_adr_lifecycle.py::test_the_repository_corpus_does_not_exceed_the_shipped_baseline`: `scripts/validation/check_adr_lifecycle.py` reported ADR-064 at 572 lines against its 500-line `size-cap` (the base record had 499). The checker says to move detail to an analysis or critique file and link it. The accepted section moved word for word to `.project-toolkit/analysis/ADR-064-amendment-2026-12-18-push-pr-retirement.md`, with its subheadings raised one level and its ADR-131 link made relative to the new folder. ADR-064 keeps the Date line and gains one **Amended by** bullet, as ADR-106 did on 2026-09-09; the ADR-131 row under Related Decisions was dropped because the bullet links it. ADR-064 is now 500 lines, and the lifecycle check reports no violation outside its baseline. The line numbers that the reviewer positions above cite (473 to 526) now refer to the same text in the amendment record. No decision text changed, so no new round ran.

## Pointer correction

A code review on 2026-12-18 found that the **Amended by** bullet named ADR-131 Amendment 2026-12-17 as the record that retires `push-pr`. The retirement decision is in the ADR-064 amendment record of 2026-12-18. ADR-131 holds the routing evidence. The bullet now says that. No decision text changed, ADR-064 stays at 500 lines, so no new round ran.

## Owner confirmation of the stub, 2026-12-18

The owner confirmed stub option A in decision D24 (`789fd19bbc`). A `/review` correctness reviewer on 2026-12-18 found that Decision 1 of the amendment record and `SPEC-ship-driver.md` still said only that the agent chose option A. Each now adds one dated sentence: "The owner then confirmed option A in decision D24 on 2026-12-18 (`789fd19bbc`)." The earlier sentence stays as history. Claims ledger row 32 records the evidence. No decision changes: option A stands.

| Reviewer | Vote | Evidence or limit |
|---|---|---|
| architect | Accept | D24 fields match ledger row 32; ADR-131 says the same; no decision changes. |
| critic | Accept with changes | Every claim verified; 32 ledger rows. Flagged `SPEC-ship-driver.md:21` ("No owner ruled on this"); that line belongs to the branch decision, not the stub, so no change. Asked that this note not cite review rounds the repository cannot show; applied. |
