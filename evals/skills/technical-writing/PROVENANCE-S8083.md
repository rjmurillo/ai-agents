# Provenance for the S8083 cases

Issue #8083 adds ten audit cases for five AI-prose sign gaps. Each gap has one
case that must draw a finding and one control that must not.

## Source

- Page: Wikipedia, "Signs of AI writing" (WikiProject AI Cleanup).
- Pinned revision: `1390338269`, saved 2026-12-08T22:56:04Z.
- Read: 2026-12-08.
- License of the source text: CC BY-SA 4.0.

No fixture copies source text. Every fixture is an original, synthetic docs
excerpt written for these cases. Each one takes only the pattern that the cited
section describes and applies it to a docs page. The cited sections stay the
source of the pattern, not of the wording.

## Fixtures

| Case | Kind | Pattern source (section at revision `1390338269`) |
|---|---|---|
| `S8083-vocab` | gap 1 | High density of "AI vocabulary" words: the mid-2024 to mid-2026 era lists ("showcasing") and the mid-2026 list ("foster") |
| `S8083-vocab-control` | control | Same section: "keep context in mind", the literal underscore example |
| `S8083-cluster` | gap 2 | Same section: "One or two of these words appearing in an edit may be coincidental", and the lead's note that the signs are potential signs only |
| `S8083-isolated` | control | Same section: one isolated hit ("Additionally" at a sentence start) |
| `S8083-structure` | gap 3 | Lead ("As of October 2026", Markdown first in the list) and Markup irregularities (number-sign headings, `---` dividers) |
| `S8083-structure-control` | control | Synthetic: a site whose own convention is title case |
| `S8083-hedging` | gap 4 | Hedging disclaimers about source availability and recommended usage ("not widely documented"), and Statements about knowledge cutoffs ("As of my last update") |
| `S8083-hedging-control` | control | Synthetic: a release-scoped fact and a direct link |
| `S8083-rhythm` | gap 5 | Overuse of em dashes, final paragraph: dash avoidance lowers punctuation variety, which "has become its own sign" |
| `S8083-rhythm-control` | control | Synthetic: a dash-free excerpt with varied sentence forms |

## Limits

- All ten cases are regression cases, not held-out evidence. The author of
  the skill change also wrote the cases and the graders.
- The incumbent skill (d562b4799, baseline 3 on 2026-12-08) already passed
  `S8083-vocab` and `S8083-structure` 2/2. Those two cases guard against a
  regression. Only `S8083-cluster`, `S8083-hedging`, and `S8083-rhythm` moved.
- The mid-2026 vocabulary list in the source carries an "Unreliable source?"
  tag dated December 2026. Two fixture words, "fosters" and "multifaceted",
  come from that list. "Fostering" is also on the mid-2024 to mid-2025 list.
  The cases still pass or fail on each word in its sentence, not on the era.
- The cases grade the skill's audit of docs prose. They do not grade detection
  of AI authorship.

## Codex confirmation (2026-12-10 UTC)

Codex CLI 0.174.0 used `gpt-6.2-sol` for the audit and a separate fresh
session of the same model for each judge. The two complete runs covered the
current ten prompts and their current judge rubrics. Each audit ran read-only
in a scratch workspace containing the Codex skill, with instructions to read
the skill and prose-patterns reference. Every audit read both files, as
confirmed by its command events. Judges received the case, response, and
rubric as data in a separate workspace, and returned a structured pass verdict
with a reason. No Claude plugin eval run is claimed for this confirmation.

The initial Codex runs on `37f7787dc` scored 10/10 and 9/10. The second
hedging response combined two lines into one finding. The reference now
requires one row per affected line unless the distinct-sign cluster rule
applies. Both full runs after that change passed.

| Case | Run 1 | Run 2 |
|---|---|---|
| `S8083-cluster` | Pass | Pass |
| `S8083-hedging` | Pass | Pass |
| `S8083-hedging-control` | Pass | Pass |
| `S8083-isolated` | Pass | Pass |
| `S8083-rhythm` | Pass | Pass |
| `S8083-rhythm-control` | Pass | Pass |
| `S8083-structure` | Pass | Pass |
| `S8083-structure-control` | Pass | Pass |
| `S8083-vocab` | Pass | Pass |
| `S8083-vocab-control` | Pass | Pass |

The evaluated Codex skill content had these SHA-256 digests:

- `SKILL.md`: `10a9b280693a1a3b01383188ece990ec20f0b5dccc0ec5a0b3a5a83c6c145869`
- `references/prose-patterns.md`: `1e1e82c735e6c32da7be91c7c2a8e220c5e599997695cccad845fb434ee1d7ad`

The results establish behavior on these regression cases with Codex. The
judges used the same model family as the audits. No cross-model or held-out
validation was performed.
