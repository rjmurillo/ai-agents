# ADR Debate Log: ADR-131 Amendment 2026-12-14, Copilot budget gate

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus after P1 fixes, 6 of 6 Accept
- **Final Status**: unchanged (accepted record, amendment in place)
- **Scope**: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`. New section `## Amendment 2026-12-14, Copilot budget gate` (10 items). Edited sentences in Status, Decision 1 (text, table row, gate paragraph, two `path:line` citations), the Order paragraph of Amendment 2026-12-08, Consequences (Negative and Neutral), Impact, and References. Frontmatter `date`.
- **Panel**: full, six seats (architect, critic, independent-thinker, security, analyst, high-level-advisor). The amendment adds executable enforcement: a gate in `scripts/skill_description_budget.py`.
- **Claims ledger**: `.project-toolkit/critique/ADR-131-copilot-budget-gate-2026-12-14-claims-ledger.md` (36 rows, with the four `adr-generator` exit gate results)
- **Prior debate logs**: `ADR-131-pr-family-admitted-2026-12-11-debate-log.md` and earlier, all closed.

## Evidence

- Direction: an orchestrator brief of 2026-12-14 that states owner rulings. It is not readable from the repository. The rulings the panel treated as fixed: no live Copilot CLI session; the 15,000 value reads INFERRED; the full-entry condition gates for the Copilot root.
- Budget script output on the branch (ledger rows 1 to 3) and the runs against the tree of `f3bfc57d57` (ledger rows 5 to 7). The analyst seat reproduced rows 1 to 7 in the convergence check.
- Evidence note `.project-toolkit/analysis/copilot-cli-skill-char-budget-2026-11-28.md`, lines 35, 57, 59, 74, 75 (ledger rows 27 to 31).

## Phase 0: related work

- Open draft PR #8086 folds `threat-modeling` and `codeql-scan` into `security-review`. It will lower the Copilot CLI listing and must lower the ratchet with it. It does not edit the budget script.
- Open issue #7801 asks to measure routing under the default skill-listing cap. Related, not a blocker.
- No open PR edits `scripts/skill_description_budget*.py` (search of open PRs on 2026-12-14 for "ADR-131" and "skill_description_budget").

## Round 1 Summary

### Agent Positions, Phase 1

| Agent | Position | Rationale |
|---|---|---|
| architect | ACCEPT_WITH_FIXES | No blocker. P2: source and fit count for the `.claude/skills` sentence, a path for a red gate, item 9 not reproducible from the repository, PR #8086 not named. |
| critic | ACCEPT_WITH_FIXES | P1: "necessary condition" wording against the observed bounds of 14,915 to 15,063; the 93-char cost holds for location `project` only; the CI path filter omitted the new gate modules. |
| independent-thinker | ACCEPT_WITH_FIXES | P1: the record understated the fill-order evidence (833 of 2,160 sessions sorted by name); 15,000 is above the largest observed full-entry total. Proposed the full-entry check as report-only and a threshold of 14,915. |
| security | ACCEPT_WITH_FIXES | P1: the CI path filter; a skill with no parseable description dropped out of a gated listing. P2: `UnicodeDecodeError`, free-text `state`, marketplace `source`, duplicate `name`. |
| analyst | ACCEPT_WITH_FIXES | No blocker. Reproduced the three pre-fold runs and the live run. P2: had not re-run ledger row 5; edits uncommitted. |
| high-level-advisor | ACCEPT_WITH_FIXES | P1: no instruction for a red gate; no recorded reason against adding `merge-resolver` back. P2: no rule for a later probe result. |

### Fixes applied

- Item 6 (Risk) rewritten from the evidence note: the bounds of the budget in effect, the gate value above the largest observed total, the ratchet as the only line under that total, the fill-order count, the open skip rule, the `project` limit of the 93-char cost, the shared budget, and the false-block case. The "necessary condition" sentence is gone.
- Code: a gated root fails when a skill has no parseable description (`HostGate.unmeasured`). Item 1 states the three failure cases. Two tests.
- The CI path filter of `.github/workflows/skill-passive-compliance.yml` matches `scripts/skill_description_budget*.py` and `tests/test_skill_description_budget*.py`. One test checks every budget module and test file against the filter.
- Item 5 states what happens when a probe reads the cap. New item 10 states what to do when the gate is red and that the spare chars do not hold one more entry near the description cap.
- Item 4 gains the fit count for `.claude/skills`. Consequences gains the false-block and small-room bullet. Impact gains the workflow row.
- Decision 1 citations follow the script: `scripts/skill_description_budget.py:92` and `:282`.
- Gate escape, recorded: the self-consistency gate of `adr-generator` passed the "necessary condition" sentence, and the refuting seat (haiku, no shell) did not read the evidence note. The critic and independent-thinker seats found both.

### Agent Positions, Phase 4 convergence

| Agent | Position | Note |
|---|---|---|
| architect | ACCEPT | No P0 or P1. |
| critic | ACCEPT | All three P1 resolved. No new gap. |
| independent-thinker | ACCEPT | Both P1 resolved. Accepts the fixed constraints on the 15,000 value and on the gating full-entry check. |
| security | ACCEPT | Both P1 closed. |
| analyst | ACCEPT | Reproduced ledger row 5 and the three pre-fold runs again; 108 tests passed in its run. |
| high-level-advisor | ACCEPT | Both P1 resolved. Accepts the reasons for the text not used. |

### Post-consensus edit (same invocation, 2026-12-14)

One sentence added to item 10 from the advisor's P2: a `max_listing_chars` raise above 14,915 gives up the observed margin of item 6, and the reviewed reason must say so. It changes no decision.

### Open P2 items, not changed

- A new Copilot-facing tree with no `gate_roots` binding fails nothing. The live binding test pins the one tree that ships today.
- A `state` relabel from INFERRED to MEASURED, and a change of the plugin `source` in `.github/plugin/marketplace.json`, stay reviewer-caught. The live binding test fails on a relabel until someone edits the test too.
- `measure_corpus` reads `*/SKILL.md` only. A nested or differently cased file is not counted. Older behavior.
- `measure_skill` does not catch `UnicodeDecodeError`. Older behavior; it ends with a traceback and a non-zero exit.
- The path filter does not list `scripts/hook_utilities/frontmatter_block.py`, the shared frontmatter parser.
- The path filter test uses `fnmatch`, where `*` crosses `/`; the CI filter does not. Every budget file sits directly under `scripts/` or `tests/`, so the two agree today.
- Item 9 names a run that needs the tree of `f3bfc57d57`; a reader repeats it with a detached worktree of that commit.
- PR #8086 is named here, not in the record.
- The independent-thinker seat's two proposals (a report-only full-entry check, a threshold of 14,915) were outside the fixed constraints. Item 6 states the gap they point at.

## Strategic review

- Chesterton's Fence: PASS. The ratchet stays; the amendment states why it exists and why the gate is added.
- Path dependence: PASS. The gate is one `gate_roots` list in a JSON file and one module; a revert of the PR removes it.
- Core vs context: N/A.
- Second-system effect: PASS. One module of about 200 lines; no new dependency.
- Overall: APPROVED.

## Recommendations

- A probe of the real cap stays an open owner decision (item 5). Until it runs, the gate is a model check.
- The next new Copilot CLI skill needs a fold or a cut in the same PR (item 10).
