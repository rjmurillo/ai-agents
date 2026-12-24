# ADR Debate Log: ADR-101 amendment, generated agent links exempt from the base-ref symlink report

## Summary

- ADR: `.project-toolkit/architecture/ADR-101-enforcement-planes.md`, the "Amended 2026-12-24 (issue #8284)" text on the Application B dispatcher bullet (line 330).
- Driver: issue #8284. `Verify dispatch closure against base` failed on the two generated links of each new agent in #8129 and #8135.
- Panel: full six seats (architect, critic, independent-thinker, security, analyst, high-level-advisor), because the change edits executable enforcement (`scripts/ci/_link_exemption.py`).
- Outcome: Consensus after two rounds. Round 1 had three Accept and three Disagree-and-Commit, no Block. Round 2 had six Accept.
- Prior debate log on the same bullet: `.project-toolkit/critique/ADR-101-rule-link-exemption-debate-log.md`. It closed by consensus with no unresolved issue to carry forward.
- Claims ledger: `.project-toolkit/critique/ADR-101-agent-link-exemption-claims-ledger.md`. Gate escapes: none in either round.

## How this panel was run, stated plainly

Each seat ran as a separate subagent with a fresh context in Round 1, and no seat saw another seat's output. Round 2 resumed the same six subagents with a list of the changes. One model family ran every seat. The security and analyst seats had read and search tools only, so they marked every claim that needs a command as UNVERIFIED. The author consolidated the findings and made the fixes; the seats did not edit files. An agent wrote the amendment under the issue's instruction to add the two classes in their own pull request; no owner decision beyond the issue is claimed.

## Change under review

`EXEMPT_ROW_CLASSES` gains the `agents` and `agents-github` binplace row classes. `is_exempt` does not change.

## Round 1: independent review

| Seat | Vote | Main point |
|---|---|---|
| architect | Disagree-and-Commit | CODEOWNERS is named as a control, but the ruleset does not require code owner review. |
| critic | Accept | Tests prove what they proved before the row table moved to the helper. |
| independent-thinker | Disagree-and-Commit | The text omits that the job is not required and that both pull requests merged. |
| security | Accept | The gate invariant holds on every vector. The substitute content controls are overstated. |
| analyst | Accept | "In the same diff" holds for a new agent only; `is_exempt` does not enforce it. |
| high-level-advisor | Disagree-and-Commit | The list grows with no stated stopping line. |

### Security vectors

Link text, target type, nested links, import roots, a file hidden from the closure, and environment plugin roots: each passed for the gate. A link must match the exact binplace text, its parent must equal the install tree, its target must exist with no link component, and an overlap with a closure path or import root is reported.

## Consolidation and resolution

| # | Finding | Priority | Resolution |
|---|---|---|---|
| 1 | CODEOWNERS overstated as a content control (architect, independent-thinker, security) | P1 | Fixed. The text says the review is requested and not required, and names pull request review as the control. |
| 2 | Need omits that the job is not required and both pull requests merged | P1 | Fixed. The cost is stated as a false red. |
| 3 | The orphan scan skips some agent file shapes | P1 | Fixed. The text names the gap. The scan itself is outside this change. |
| 4 | No stopping line for the list | P1 | Fixed. The `lib` and hook rows stay reported, and the text denies precedent. |
| 5 | Unrelated tool churn in `.serena/project.yml` | P1 | Left out of the commits. |
| 6 | A rule derived from the invariant is not listed as rejected | P2 | Fixed, with the `.github/hooks` reason. |
| 7 | "In the same diff" is not enforced for an existing target | P2 | Fixed. The sentence covers a newly added agent. |
| 8 | Rollback omits the tests; front matter date is old | P2 | Fixed. |
| 9 | Agent frontmatter may also declare hooks or MCP servers | P2 | Text widened from "name its tools" to "set its tools". No seat checked the harness documentation, so the text does not claim more. |
| 10 | `_link_exemption.py` says a pull request cannot set a plugin root; a tracked settings file has an `env` block | P2 | Recorded, not edited. The sentence predates this change, and security found that the local gate fails closed on that path. |
| 11 | ADR-101 is at 499 of 500 lines, and line 330 keeps growing | P2 | Recorded. Moving the exemption history to its own record is optional later work. |

## Round 2: convergence check

| Seat | Position | Note |
|---|---|---|
| architect | Accept | Found no wrong claim. |
| critic | Accept | Confirmed the ruleset and both red merges against live GitHub. |
| independent-thinker | Accept | Required-check finding rests on rulesets; the classic protection query was blocked. |
| security | Accept | Asked for the closure half of the `.github/hooks` claim. A probe after the vote found 0 overlaps, and the ledger row now says so. |
| analyst | Accept | Refuted no changed claim. |
| high-level-advisor | Accept | Found no wrong claim. |

## Outcome

Consensus. No P0 was raised in either round, and no dissent remains.
