# ADR Debate Log 8: ADR-127 Amendment 2026-12-12, driver byte cap excludes shared partials

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: `.project-toolkit/critique/ADR-127-debate-log-7.md`
- **Claims ledger**: `.project-toolkit/critique/ADR-127-claims-ledger-8.md` (28 rows)
- **Outcome**: Consensus. Round 2: architect, critic, independent-thinker, security, and high-level-advisor Accept; analyst Disagree-and-Commit with both remaining fixes applied.
- **Final Status**: accepted (unchanged; consensus covers the amendment only)
- **Panel**: architect, critic, independent-thinker, security, analyst, high-level-advisor. Full panel.
- **Authority**: owner decision D18, Option C, 2026-12-12, issue #7581: the 12 KiB (12,288 B) driver cap excludes shared partials. The panel reviewed how the amendment implements the ruling, not the ruling.
- **Scope**: Decision 2 cap line, Decision 8 byte-budget bullet, `## Amendment 2026-12-12`, and `.project-toolkit/specs/SPEC-skill-driver-shape.md` R5 item 4. `.project-toolkit/specs/SPEC-ship-driver.md` has no 12 KiB rule (ledger row 18) and is unchanged.
- **Date**: 2026-12-12

## Round 1

### Key Issues Addressed

- P1 (analyst, refuting seat): item 7 said `skill_size.py` warns on the rendered `src/claude/skills/ship/SKILL.md`. `_SKILL_TREE_PREFIXES` at `scripts/validation/skill_size.py:120` scans `.claude/skills` and `src/copilot-cli/skills` only, and the scan does not follow the `.claude/skills/ship` symlink. The warning prints on the Copilot mirror (18,669 B at `b532302996`).
- P1 (architect, critic, independent-thinker): "A driver declares no `size-exception`" had no assertion in item 6.
- P1 (critic, independent-thinker): nested partials were undefined. The renderer expands partials transitively.
- P1 (critic, high-level-advisor): a partial that loses its second user fails a driver in a PR that did not touch it, with no owner named.
- P1 (independent-thinker): item 8 understated the gaming headroom and implied a review control that no check backs.
- P1 (architect): the spec omitted the `size-exception` rule; "standalone" was prose, not the grammar's definition.
- P1 (security): the amendment did not say that Decision 7 still treats partial text as prompt surface.
- P1 (high-level-advisor): drop the two-user rule and treat every partial as excluded.
- P2: Decision 2 tied the cap to "the warning line"; the spec copied the 20,480 B literal; `SKILL_BYTE_TARGET` coupling; template with no partials; agent templates; ledger rows missing for lines 70 and 71, PR #8107, and the ADR merge date; debate log 8 not yet on disk.

### Major Changes Made

- Item 7 now states the `skill_size.py` scan scope and that the Copilot mirror prints the warning. It adds that Decision 7 is unchanged, partial text included.
- Item 4 puts the ceiling on both rendered host files and states the headroom (1,929 B Claude, 1,811 B Copilot at `b532302996`). A change to `SKILL_BYTE_TARGET` needs an amendment.
- Item 5 forbids `size-exception`, a second include of one partial, and nested partials. No partial includes another on `bf608a7ba5` (ledger row 24); a driver that needs nesting amends first.
- Item 6 asserts items 3 to 5, uses the grammar module's own `_PARTIAL_TAG_RE` and `_is_standalone`, and names the owner: the change that removes a partial's second user fixes the driver or keeps the user.
- Item 2 defines standalone by the grammar, renders from a temporary file, and covers a template with no shared partial.
- Item 1 counts direct includes from other skills' templates; agent templates do not count.
- Decision 2 cites "the value of `SKILL_BYTE_WARNING`". Spec R5.4 names both constants and lists the item 5 rules.
- Ledger rows 20 to 28 added.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Disagree-and-Commit. Numbers reproduced; spec and grammar definition gaps. |
| critic | Disagree-and-Commit. Nesting, shared-set gaming, action at a distance. |
| independent-thinker | Disagree-and-Commit. Reproduced every number; gaming bound understated; three-user rule proposed. |
| security | Accept. Prompt surface unchanged; asked for an explicit Decision 7 sentence. |
| analyst | Disagree-and-Commit. `skill_size.py` scope error; ledger gaps. |
| high-level-advisor | Disagree-and-Commit. Proposed dropping the two-user rule; headroom unstated. |

### Not adopted

- Drop the two-user rule (high-level-advisor). D18 excludes "shared" partials. Excluding every partial lets a single-use partial hold all driver prose with no second skill. The high-level-advisor accepted this in round 2.
- Three-user rule (independent-thinker). Two users is the plain reading of "shared" and no evidence shows two is gamed. The residual is stated in item 8; the owner can tighten it. The independent-thinker accepted in round 2.
- Rule-content gating for security partials (security P1-2). Outside the D18 scope; Decision 7 gates any rendered change. Security withdrew it.
- Filing a follow-up issue for a template-aware `skill_size.py` (critic P2, high-level-advisor). An agent may only flag an issue; the PR body flags it for the owner.
- Moving the evidence block to this log (high-level-advisor P2). The owner brief requires the evidence, with date and SHA, in the amendment.
- Column-0 tags (independent-thinker P2). Item 2 measures through `render`, so indentation counts correctly.
- Symlink and encoding mechanics for the test (security P2). `render` already rejects symlinked partials (`build/scripts/skill_template_grammar.py:275` and `:318`); test mechanics belong to the decision 8 test PR.

## Round 2

All six seats re-read the revised diff.

| Agent | Position |
|-------|----------|
| architect | Accept. Re-checked the Copilot size, `_SKILL_TREE_PREFIXES`, and the nesting absence. |
| critic | Accept. P2 only: agent templates (applied in item 1). |
| independent-thinker | Accept. Re-checked 18,669 B, line 120, and the nesting grep. |
| security | Accept. P1-1 closed; P1-2 withdrawn. |
| analyst | Disagree-and-Commit. Two fixes: item 8 headroom sentence and the ledger row range. Both applied. |
| high-level-advisor | Accept. P2: reword item 8 headroom sentence (applied). |

### Changes after round 2

- Item 8: "A driver with few shared partials can hold more than 12,288 B of partial text under the ceiling." This replaces a sentence that read as a measured claim about `ship` (analyst, high-level-advisor).
- Ledger gate result now cites rows 1 to 28. Row 28 records that the scan does not follow the `.claude/skills/ship` symlink (architect P2, checked).
- Item 1: an include from an agent template does not count (critic P2).

### Dissent recorded

- Analyst: Disagree-and-Commit; rows 23 and 25 were not re-run by that seat (no shell). The architect and independent-thinker re-ran row 23; row 25 comes from `git log` in the ledger.
- Independent-thinker P2: no gate stops a later PR from removing a partial's second user. The affected driver's byte test fails when CI selects it.

### Next Steps

After this amendment merges, issue #7586 rebases, adds the decision 8 byte-budget and call-budget tests to `tests/skills/ship/`, and runs its final candidate pass.

## Review follow-up, 2026-12-12

`/review` round 1 on the panel-accepted tip returned PASS on spec-compliance, analyst, decision-rigor, roadmap, and doc-accuracy, and WARN on correctness (no defect; that seat could not run `git show` on `b532302996`). Three low findings were applied as wording fixes that narrow claims and change no accepted invariant:

- The introduction scopes "the cap cannot be met" to `ship`, the only driver measured so far (analyst, decision-rigor).
- Item 6 says the first decision 8 byte-budget test lands with the `ship` driver (issue #7586), and that review enforces items 3 to 5 until a driver has it (decision-rigor, roadmap).
- Spec R5.4 says "names each partial at most once", matching item 5 (correctness).

Not changed: the frontmatter `date` moves to 2026-12-12 because the `adr-generator` Amend mode updates it; earlier amendments did not. No panel re-vote: no accepted invariant changes.
