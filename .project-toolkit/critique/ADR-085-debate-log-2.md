# ADR-085 Amendment 2026-12-30 review: current vendor facts

## Summary

- Prior debate log. [ADR-085 debate log](ADR-085-debate-log.md).
- Claims. [Claims ledger](ADR-085-amendment-2026-12-30-claims-ledger.md).
- Scope. The factual amendment to Findings 1 and 2 of [ADR-085](../architecture/ADR-085-cross-harness-permission-surface-asymmetry.md), and the text that rests on them.
- Panel. Architect, critic, and security. The change touches no executable enforcement. Security joined because Finding 2 is a security claim.
- Before the panel. One analyst seat tried to refute the ledger. Its five findings were answered in the ledger and in Finding 1.

## Round 1

| Seat | Vote | Main reason |
| --- | --- | --- |
| Architect | Disagree-and-Commit | Four P1 findings to fix before the commit |
| Critic | Block | The draft changed the Decision 1 fidelity test |
| Security | Block | The draft dropped "redirects" and "auto-deny" from that test |

### Findings and resolution

Each row has the highest priority that any seat gave. The architect's four P1 findings are the P0 row and
three of the P1 rows.

| Priority | Finding | Resolution |
| --- | --- | --- |
| P0 | All seats: the draft reworded the Decision 1 fidelity test and added a rule about undocumented behavior, while the note said no decision changes | Fixed. The committed test is back. Only its reason changed, because the old reason was refuted |
| P1 | Security: the redirect text overstated the protection | Fixed. It names the regular permission flow, commands Claude Code can analyze, and unchecked targets |
| P1 | Security and critic: the probe result was too general | Fixed. The text names the tested forms and what was not measured |
| P1 | Architect and critic: the Copilot runtime probe lost its conditions | Fixed. Finding 1 states `--allow-all-tools` and the folder that was not marked trusted |
| P1 | Architect and critic: "Ships with plugin" went from Yes to No for Claude, too broadly and with no note | Fixed. The cell is limited to a plugin-root `settings.json`, and the amendment note says so |
| P1 | Critic: the Copilot settings file can register hooks | Fixed. Finding 1 says so and limits the gap to declarative rules |
| P1 | Architect: two cited harness-reference pages hold older Copilot facts | Fixed. Both citations name Copilot 1.0.72-1 and point to Finding 1 |
| P2 | Security: the migrate-only alternative left out Finding 3 | Fixed |
| P2 | Architect and critic: ledger row R2 missed ADR-107 lines 765 to 766 | Fixed |
| P2 | Security: say that folder trust is not a review of each rule | Declined. The record makes no claim about what trust reviews. Security accepted this |

Decision 1 also changed in its portability item. "Permission surface" became "command-rule surface",
and managed config joined the list of surfaces that do not qualify. Managed config was never a
repository file, so no result changes.

## Round 2

| Seat | Vote | Open findings |
| --- | --- | --- |
| Architect | Accept | Two P2: list the portability edit here, and commit this log with the amendment |
| Critic | Accept | Four P2 text corrections |
| Security | Accept | Two P2 text corrections |

The P2 corrections are in the committed text. The critic said that they need no further vote. With
duplicates merged, they are:

- The note and Finding 1 say "plugin-root `settings.json`", not "plugin".
- Finding 2 says that the redirect inside the project still asked with a bare `Edit` rule allowed.
- Finding 2 says that the handling of `~` and brace expansion under migration was not measured.
- The Serena memory names the page and the tested forms.

## Fresh critic after the panel

A new critic with no part in the debate read the commit and asked for changes. No finding changed a
disposition.

| Severity | Finding | Resolution |
| --- | --- | --- |
| Blocker | A committed Copilot skill can carry `allowed-tools`, so "no committed file allows tools by rule" was false | Fixed. The definition covers rules for the whole repository, and the table has a row for the skill field. D-A holds, because it needs a deny rule |
| Should | The amendment note hid the portability edit in Decision 1 | Fixed. The note names it. The item now speaks of command or tool guards only |
| Should | The ledger cut a denial text short, read too much into the `&&` run, and left out two limits of the plugin probe | Fixed in rows P5 and P7, and below the plugin table |
| Should | Finding 1 did not say that the probe's rule files were uncommitted | Fixed |
| Should | The memory said that a permission rule has no target on Copilot | Fixed. It has no committed target for a deny rule |
| Should | The counts in this log did not match its tables | Fixed |

## Self-consistency

The architect compared every Decision with every other Decision and with Consequences. The amendment
creates no contradiction.

## Outcome

Consensus in round 2: three Accept. ADR-085 remains accepted. No disposition changes: D-A stays
retired, and D-B stays deleted.

Records that still use the older, broader wording are not edited here: ADR-107, ADR-112, and REQ-043.
Ledger row R2 lists the lines.
