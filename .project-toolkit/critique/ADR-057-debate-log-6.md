# ADR Debate Log 6: ADR-057 Amendment 2026-12-01 moves to an analysis file

## Summary

- **Rounds**: 2 of 10 complete
- **Prior debate log**: `.project-toolkit/critique/ADR-057-debate-log-5.md`
- **Outcome**: consensus (round 1, confirmed in round 2): 2 Accept. Closed.
- **Final Status**: accepted (unchanged; the review covers the move only)
- **Panel**: reduced panel, architect and critic. The change moves text and changes no decision, gate, or rule, so it is a prose edit under the AGENTS.md panel trigger. Debate log 5 holds the full six-seat review of the moved text.
- **Claims ledger**: `.project-toolkit/critique/ADR-057-claims-ledger.md`, row 20 of section "Amendment 2026-12-01 (agent corpus migration)", now cites `evals/agents/run.py:140` (139 at 53e65aae06).
- **Out of debate**: every decision of Amendment 2026-12-01, closed in debate log 5.
- **Date**: 2026-12-01

## Change under review

ADR-057 reached 522 lines with Amendment 2026-12-01 (commit 79263f154c, 2026-12-01), over the 500-line cap in `scripts/validation/check_adr_lifecycle.py` (`SIZE_CAP_LINES`). The amendment text moved to `.project-toolkit/analysis/ADR-057-amendment-2026-12-01-agent-corpus-migration.md`. ADR-057 keeps a link in Cost Expectations, a sentence at the end of the Amendment 2026-11-28 section, and a References bullet. The moved text equals the removed text except one added anchor in item 6: "(`shutil.copytree` at `evals/agents/run.py:140`)". ADR-057 is now 498 lines.

## Round 1

| Seat | Vote | Main issues |
|---|---|---|
| Architect | Accept | P2-1: a reader who scans the amendment headings does not find the agent corpus decision. P2-2: the line 140 anchor holds only if `evals/agents/run.py` lands in the same commit. P2-3: the analysis file names this log before it exists. |
| Critic | Disagree-and-Commit | P1-1: the first file name, `agent-corpus-migration-amendment-2026-12-01.md`, does not match `ADR_PATH_RE` in `scripts/validation/git_hook_policy.py`, so a later edit of decision text would commit with no debate log. P1-2: the same as architect P2-3. P2-1: the Cost Expectations pointer leaves out "no dollar cap" and "merged or abandoned". P2-2: `scripts/eval/README.md` cites item 6 with no link. |

Consensus: 2 of 2 Accept or Disagree-and-Commit.

Both seats checked text fidelity (one changed line, item 6), the anchor against `evals/agents/run.py`, the 498-line count, and that no test or script parses the ADR-057 amendment headings. Neither found a decision change.

### Round 1 resolutions

1. **Critic P1-1.** The file is renamed to `ADR-057-amendment-2026-12-01-agent-corpus-migration.md`. The name matches `ADR_PATH_RE`, so the `adr-review` pre-commit job gates every later edit of it that is not frontmatter-only. Precedent: `.project-toolkit/analysis/ADR-042-python-migration-feasibility.md` and other `ADR-NNN-*` files in that directory. The links in ADR-057 and `scripts/eval/README.md` use the new name.
2. **Critic P1-2, architect P2-3.** This log lands in the same commit as the analysis file.
3. **Critic P2-1.** The Cost Expectations pointer now says "with no dollar cap" and "ending when PR A3 closes (merged or abandoned)", the words of item 5.
4. **Architect P2-1.** The last paragraph of the Amendment 2026-11-28 section now says that Amendment 2026-12-01 extends the migration to the agent corpus and links the file. The sentence joins an existing line, so the ADR stays at 498 lines.
5. **Architect P2-2.** The `evals/agents/run.py` change lands in the commit before the analysis file, so the line 140 anchor holds at every commit that carries it.
6. **Critic P2-2.** `scripts/eval/README.md` links the analysis file where it cites item 6.

Each change is the smallest fix the raising seat proposed, and none changes a decision.

## Round 2 (confirmation of the round 1 changes)

| Seat | Vote | New issues |
|---|---|---|
| Critic | Accept | P2-a: the `scripts/eval/README.md` link did not resolve from `scripts/eval/`. P2-b: the analysis file header named two of the three ADR links. |

The architect voted Accept in round 1 and raised only P2 items, each applied as that seat proposed, so the architect seat did not rerun.

### Round 2 resolutions

1. **Critic P2-a.** The README link is now `../../.project-toolkit/analysis/ADR-057-amendment-2026-12-01-agent-corpus-migration.md`. Not adopted: the root-relative form the critic proposed. After the rename the link matches the ADR link pattern of `scripts/validation/check_adr_links.py`, which rejects a target that starts with `/`. For the same reason the three ADR-057 links are now `../analysis/...`. The checker reports 0 violations.
2. **Critic P2-b.** The analysis file header names all three ADR links.

The debate closes at round 2 with consensus, 2 of 2 Accept. Dissent on record: none.

## Record corrections (2026-12-01, after close)

The `/review` decision-rigor axis found three record errors in this log. They change no vote and no decision. The text above stays as closed; these lines correct it.

1. **Summary, Outcome.** Round 1 was architect Accept and critic Disagree-and-Commit. Round 2 was critic Accept. "2 Accept" is wrong for round 1.
2. **Round 1 resolutions 1 and 6, round 2 resolution 1.** The `scripts/eval/README.md` link landed in commit 733f785228 (2026-12-01), not in commit 3113f2dd8d, which adds this log.
3. **Round 1 resolution 3.** The edit also replaced "exempts the agent passes of its PR A3 from both" with the item 5 wording: "from the $50 reassessment line" and "outside the $260 exception". The new text follows item 5, so the pointer now matches the amendment.
