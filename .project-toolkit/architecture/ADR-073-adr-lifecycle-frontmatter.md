---
id: ADR-073
status: accepted
date: 2027-01-01
decision-makers: [rjmurillo]
supersedes: []
superseded-by: null
explainer: null
implemented: true
---

# ADR-073: Machine-Readable ADR Lifecycle Frontmatter

## Status

Accepted (2026-06-19). Requested by issue #2583 (labels `agent-architect`, `agent-explainer`, `area-skills`, `priority:P1`, `adr-followup`).

A 6-agent adr-review debate ran on the first draft (architect, critic, independent-thinker, security, analyst, high-level-advisor; debate log at `.project-toolkit/critique/ADR-073-debate-log.md`). Consensus: DISAGREE-AND-COMMIT, no substantive blocks. This revision incorporates the P1 findings: scope is now committed only to Phase 1 (optional, unenforced fields) with backfill and the enum gate deferred and consumer-gated; `status: accepted` is bound to adr-review evidence; `explainer` is display-only and no-auto-fetch; the `yq` example was replaced with the repo's `python-frontmatter`; backfill is acknowledged as non-mechanical (triage for ADR-072, ADR-055); and the `implemented` precedent is cited precisely (adr-best-practices.md line 42).

Accepted 2026-06-19 by repo-owner authorization (rjmurillo), bound to the 6-agent adr-review consensus evidence at `.project-toolkit/critique/ADR-073-debate-log.md` (DISAGREE-AND-COMMIT, no substantive blocks) per the Phase-3 acceptance gate. Phase-1 tooling (optional, unenforced lifecycle frontmatter) ships with this acceptance under #2583.

## Date

2026-06-19

## Context

ADRs in this repository record lifecycle state as prose inside the `## Status` section. The canonical template (`.project-toolkit/architecture/ADR-TEMPLATE.md`) offers `[Proposed | Accepted | Deprecated | Superseded by ADR-XXX]`, and `adr-best-practices.md` instructs authors to "Mark the old ADR as `Superseded by ADR-NNN`". This is the stock MADR convention, and for a human-read decision log it is fine.

It is the wrong fit for an agent-operated repository. Three forces drive a decision now:

1. **No machine-readable current state.** "Which ADRs are accepted right now" cannot be answered without parsing prose. Free-text status like "Proposed. Architect design review completed (verdict: APPROVE WITH CHANGES); this ADR may exist as `Proposed` but MUST clear the five approval conditions..." (ADR-072, lines 5 to 10) is unparseable by an enum filter.

2. **Supersession and implementation have no structured field; status reconciliation is unowned.** The canonical parser `.claude/skills/adr-review/scripts/detect_adr_changes.py` (`_get_adr_status`, lines 40 to 48) already reads an optional `status:` line via `re.search(r"(?m)^status:\s*(.+)$", ...)` and defaults to `proposed`. So a single `status:` line is already consumed, but it is not the authoritative source (the human-read `## Status` prose is), the two are never reconciled, and supersession and implementation state have no machine-readable field at all. Every other consumer that wants current state re-scrapes the prose body.

3. **The `implemented` gate is already sanctioned but cannot be used yet.** `adr-best-practices.md` (line 42, shipped in PR #2586 for issue #2582) already says a project "may add optional `implemented` metadata that flips at the first merged change" to decide amend-versus-supersede, but adds: "Do not emit that field unless the project's ADR template or existing ADRs already use it." The field is authorized in principle and blocked in practice, because no template defines it. Adopting the schema is the act that unblocks it.

Research (verified 2026-06-11, recorded on #2583): no upstream spec (Nygard, MADR 4.0.0, AWS, GDS Way, arc42) defines a machine-readable `supersedes`/`superseded-by` field pair. It exists only in tooling conventions: `adr-tools` flips the prior record's status via `adr new -s`. Current-state discoverability is conventionally solved by generated views over a clean log, and those views need clean metadata to read.

## Decision

Adopt a queryable lifecycle frontmatter schema as the machine-readable source of truth for ADR state, keeping a human-readable `## Status` prose section as an optional secondary rendering, present only when it carries something the enum does not.

Add a YAML frontmatter block to the canonical ADR template:

```yaml
id: ADR-NNN
status: proposed | accepted | rejected | deprecated | superseded   # enum, no prose
date: YYYY-MM-DD          # last updated
decision-makers: []
supersedes: []            # ADR ids this record supersedes
superseded-by: null       # ADR id that supersedes this record, or null
explainer: null           # link to a living design doc, if paired
implemented: false        # flips true at first merged change; gates amend-vs-supersede
review-by: null           # YYYY-MM-DD this record must be decided or revisited, also stated in prose; required while proposed, else null when no calendar deadline
```

The frontmatter `status` enum is authoritative for tooling. A prose `## Status` section is optional. It is permitted when it carries nuance the enum cannot (review verdicts, conditions to reach Accepted, the conditional state ADR-072 uses today). It is forbidden when it only restates the frontmatter: the enum word alone, or the enum word with a date or the `superseded-by` target. When a section is present and the two disagree, the frontmatter wins, the gate flags the drift, and the author reconciles by editing the prose to match; the gate never silently rewrites prose.

Two integrity rules bind the schema from the start, because the review of this ADR surfaced both as exploitable gaps:

- **`status: accepted` is not a self-asserted approval.** A hand-edit of frontmatter to `accepted` MUST NOT be treated as governance approval. The Phase 3 gate accepts a transition to `accepted` only when the same change carries adr-review consensus evidence (the debate-log artifact path under `.project-toolkit/critique/`). Without that binding, the enum is a forgeable approval signal.
- **`explainer` is a display-only link.** Tooling and agents MUST NOT auto-fetch the `explainer` URL (it is a poisoning and SSRF surface; CWE-918). It is metadata for human click-through, and the gate SHOULD constrain it to in-repo paths or org-internal URLs.

Scope discipline: only **Phase 1 (additive, optional fields) is committed by this decision**. The backfill (Phase 2) and the enforced enum gate (Phases 3 to 4) are explicitly deferred and are conditional on a concrete consumer existing (a stale-ADR detector, a generated current-state index, or a dependency viewer). Optional fields with no consumer are cheap; a 72-file backfill and a blocking gate with no consumer are not. This answers the "no consumer today" objection: adopt the schema so future tooling has clean metadata to read, without paying the migration cost until that tooling is real.

Roll out in phases, each independently shippable and reversible. The enum gate (the only breaking step) ships last, after every existing ADR carries valid frontmatter, and only once a consumer justifies it.

This ADR records the decision and the migration contract. It does not itself ship the template change; it is written in the current format so it does not depend on its own not-yet-accepted schema.

## Prior Art Investigation (Required when changing existing systems)

### What Currently Exists

- **Structure/pattern being changed**: ADR lifecycle state recorded as prose in `## Status`; supersession recorded as the free-text phrase `Superseded by ADR-NNN`.
- **When introduced**: Convention inherited from the project canonical template `.project-toolkit/architecture/ADR-TEMPLATE.md`; reinforced by `adr-generator/references/adr-best-practices.md`.
- **Original author and context**: Adopted from MADR/Nygard, the widely used community conventions, when the ADR log was established.

### Historical Rationale

- **Why was it built this way?** MADR and Nygard target human-maintained logs where prose status is readable and sufficient. The repo adopted the community default rather than inventing a schema.
- **What alternatives were considered?** None recorded at adoption time; the community default was taken as-is.
- **What constraints drove the design?** Familiarity and tooling compatibility with `adr-tools` and MADR linters.

### Why Change Now

- **Has the original problem changed?** Yes. The consumer is now agents and CI tooling, not only humans. Prose status blocks enum filtering and forces body scraping.
- **Is there a better solution now?** Yes. Frontmatter is parseable by Python frontmatter tooling and by agents, with no loss of the human prose section.
- **What are the risks of change?** Backfilling 72 existing ADRs; a gate that requires the enum becomes a tripwire on any un-migrated record. Mitigated by shipping the gate last and defaulting missing frontmatter to `proposed` during migration.

## Rationale

### Alternatives Considered

| Alternative | Pros | Cons | Why Not Chosen |
|-------------|------|------|----------------|
| Keep prose status (status quo) | Zero migration; matches MADR/Nygard; no tooling work | No machine-readable state; every consumer re-implements prose scraping; `implemented` stays a human judgment | Does not solve the stated problem; the forces that motivated #2583 remain |
| Generated index/view over prose bodies | No per-ADR change; one script produces a current-state table | The generator must still scrape prose, the exact brittleness we want to remove; drift between bodies and index; no per-record source of truth | Moves the parsing problem rather than removing it |
| Minimal status-only frontmatter (status enum only, defer the rest) | Delivers the queryability benefit at about 20% of the schema and author burden; no supersedes/explainer/implemented to maintain until a consumer needs them | Does not solve supersession or the `implemented` gate, the two forces #2583 and #2582 raised | Partly chosen: the chosen option ships the full schema but makes every field except `status` optional and unenforced, which collapses to this option in practice until a consumer appears |
| Adopt `adr-tools` wholesale | Battle-tested `adr new -s` supersession; community tooling | Heavy dependency; imposes its directory and numbering conventions; conflicts with this repo's `ADR-NNN-slug.md` + `check_adr_uniqueness.py` gate | Disproportionate to the need; we want one field pair, not a toolchain swap |
| Lifecycle frontmatter, gate enforced immediately | Clean enum from day one | The enum gate fails every un-backfilled ADR on the first run; breaks `main` until all 72 are migrated in one change | Rejected in favor of the same schema with a phased, consumer-gated rollout (chosen) |
| **Lifecycle frontmatter, additive first, gate consumer-gated (chosen)** | Machine-readable state; one Python frontmatter query for current state; objective `implemented`; additive and reversible; Phase 1 commits only optional fields | Backfill cost (deferred); optional prose beside the frontmatter to reconcile; YAML in ADRs is new to this repo | Chosen: gets the schema in place now at near-zero cost, defers the expensive enforced migration until a real consumer justifies it |

### Trade-offs

The chosen option allows a second representation only where it earns its place: the frontmatter `status` enum always exists, and a prose `## Status` section may exist beside it when it carries review nuance the enum cannot. Where both exist they can drift, and the gate makes drift visible rather than silent. A section that only restates the enum adds drift risk and no information, so the gate rejects it. The phased rollout trades a longer migration for never breaking `main` on an un-backfilled record.

## Consequences

### Positive

- Current state is one query, no body parsing. Using the repo's existing Python frontmatter dependency (`python-frontmatter`, per ADR-042 Python-first; `yq` is not in the toolchain):

  ```python
  import pathlib, frontmatter

  for p in pathlib.Path(".project-toolkit/architecture").glob("ADR-*.md"):
      post = frontmatter.load(p)
      if post.get("status") == "accepted":
          print(post.get("id"), p.name)
  ```

- Supersession becomes a structured frontmatter edit the generator and review skills can perform and the gate can verify, replacing free-text prose edits.
- `implemented` gives the amend-vs-supersede rule (adr-best-practices.md line 42, from issue #2582 / PR #2586) an objective, git-checkable gate, and satisfies that guidance's precondition ("do not emit unless the template uses it") by defining it in the template.
- `explainer` operationalizes the lean-ADR plus linked-design-doc split (Azure Well-Architected: "the decision must be clear and stand alone").
- Structured `status` removes the brittle body-regex path, reducing the regex-edge-case and ReDoS surface that prose scraping invites.

### Negative

- Backfill of 72 existing ADRs is required before the enum gate can be enforced, and it is not purely mechanical. Several records resist a clean prose-to-enum map: ADR-072 carries conditional status ("Proposed... MUST clear five approval conditions"), and ADR-055 uses an inline `**Status**: Accepted (supersedes ADR-024, ADR-025)` format. Expect a triage pass on roughly 10 to 20 percent of records. This is the main reason backfill is deferred, not committed, by this decision.
- Where an optional prose `## Status` section exists beside the frontmatter enum, it introduces a sync burden and a drift class. The gate flags drift but cannot author the human nuance; reconciliation is a manual author step, and hooks can fail open (ADR-066), so drift is possible in practice.
- A hand-edited `status: accepted` is a forgeable approval signal unless the Phase 3 gate binds the transition to adr-review consensus evidence. The schema is security theater until that binding exists; this ADR makes the binding a Phase 3 precondition.
- The `explainer` URL is an injection and SSRF surface if any tool auto-fetches it. Mitigated by the display-only, no-auto-fetch invariant above, which the gate must enforce.
- Authors and agents must learn one more block; malformed YAML frontmatter can fail parsing for every downstream consumer at once. Mitigated by mandating `yaml.safe_load` and validating frontmatter in CI.

### Neutral

- ADRs gain a YAML frontmatter block, aligning their on-disk shape with skills and rules that already use frontmatter.
- The prose `## Status` section is no longer required. A record whose section only restated the enum loses it, and readers take status from the frontmatter. Authors who need nuance keep the section, so reading habits change only for bare restatements.
- `detect_adr_changes.py` already reads an optional `status:` line, so Phase 1 changes what is authoritative, not whether a `status:` line is parsed.

## Impact on Dependent Components

| Component | Dependency Type | Required Update | Risk |
|-----------|----------------|-----------------|------|
| `adr-generator/references/adr-template.md` and `ADR-TEMPLATE.md` | Direct | Add the frontmatter block with safe defaults (Phase 1) | Low |
| `adr-generator` SKILL (Phases G3, G5) | Direct | Emit and populate frontmatter; set `status: proposed` | Low |
| `adr-review` checklist and `detect_adr_changes.py` | Direct | Already reads `status:` (line 48); extend to read `superseded-by` and validate the enum; bind `accepted` to a debate-log artifact | Medium |
| `validate-adr` gate hooks | Direct | Switch to frontmatter-parse with `yaml.safe_load`; enforce enum and bidirectional supersession only after backfill and only once a consumer exists | High |
| Existing 72 ADRs under `.project-toolkit/architecture/` | Direct | Deferred backfill with a triage pass for conditional/inline status (ADR-072, ADR-055) | Medium |
| `src/copilot-cli/` mirrors of the adr skills | Indirect | Regenerate via `build/scripts/build_all.py` | Low |

## Implementation Notes

Phased rollout. Each phase is a separate PR.

1. **Phase 0 (this ADR).** Record the decision; run `adr-review`; obtain human approval. No tooling changes.
2. **Phase 1 (additive, reversible; the only phase this decision commits).** Extend the canonical template and `adr-generator` with the frontmatter fields. Only `status` is meaningful immediately; `supersedes`, `superseded-by`, `explainer`, `implemented` are optional with safe defaults (`null`, `false`). New ADRs get machine-readable state. Existing ADRs are untouched. Queries tolerate missing fields (default to `proposed`, matching `detect_adr_changes.py` today). No gate enforcement.
3. **Phase 2 (backfill; deferred, consumer-gated).** Add frontmatter to the 72 existing ADRs. Supersession is mostly mechanical (parse `Superseded by ADR-NNN`), but a triage pass handles conditional status (ADR-072) and inline-formatted status (ADR-055). `implemented` is derived from whether a merged change references the ADR. Do not start until a concrete consumer (below) exists.
4. **Phase 3 to 4 (enforce; deferred, consumer-gated).** Flip the `validate-adr` gate to frontmatter-parse using `yaml.safe_load`, require a valid `status` enum, enforce bidirectional supersession (`X.superseded-by: Y` implies `Y.supersedes: X`), and gate a transition to `status: accepted` on the presence of an adr-review debate-log artifact under `.project-toolkit/critique/`. Ship only after Phase 2 completes, so the enum gate is never a tripwire on an un-migrated record.

**Consumer trigger and success metric.** Phases 2 to 4 proceed only when at least one concrete consumer is built: a stale-ADR detector, a generated current-state index, or a dependency viewer. Success is measured by that consumer reading frontmatter instead of scraping prose, and by zero prose-vs-frontmatter drifts surviving a gate run. If no consumer materializes, the schema stays at Phase 1 (optional, unenforced) indefinitely, which is the intended low-cost resting state.

## Amendment 2026-09-29: prose Status is optional

Issue #5242 recorded that this ADR retained the prose `## Status` section unconditionally while the owner directed removing it where it duplicates the frontmatter. The owner chose option A. Prose `## Status` is optional, and forbidden only when it merely restates the frontmatter status enum. The six places the issue named are amended in the Decision, Options, Trade-offs, Consequences and Negative and Neutral lists above.

What the gate enforces after this amendment:

- No prose section is never a violation. Presence is not required.
- A section that only restates the enum is a `prose-frontmatter-agree` violation, reported for deletion.
- A section with nuance must still open with the frontmatter enum word (`prose-frontmatter-agree`).

The new rule shares the `prose-frontmatter-agree` count instead of adding a check name. The base-ref baseline reader rejects a baseline whose keys differ from the code's check list, so a new name would fail every branch against a base that lacks it. Issue #5273 tracks splitting the count.

`ADR-TEMPLATE.md` and its adr-generator copy stop offering `## Status` as a default section and describe when to add one.

## Amendment 2026-10-13: optional review-by date

Issue #5193 found ADR-002 and ADR-039 seven months past a provisional window that only prose recorded. Nothing could notice. The owner chose to amend this ADR rather than file a new one. The change is one additive optional key with a safe default, so it reverses nothing. A second record would split one schema across two files.

`review-by` is `null` or a `YYYY-MM-DD` date. It records a calendar deadline the prose already commits to: a provisional window, a trial period, a re-review checkpoint. A revisit that fires on a condition ("if the eval sets change") is not a date, so it carries `null`. Writing a date there would invent a deadline the prose never made.

What the gate enforces after this amendment, as three named checks in `check_adr_lifecycle.py`:

- `review-by-format`: a value that is not a real `YYYY-MM-DD` date. Applies to every status.
- `review-by-prose-date`: a `proposed` or `accepted` record whose prose does not state the same date. The field is a second place a deadline is written, and the prose is the first. The check keeps the two from drifting.
- `review-by-past-due`: a `proposed` or `accepted` record whose date is before today (UTC). A record due today is on time.

A `superseded`, `deprecated`, or `rejected` record is history, so its date is moot.

The clock is a parameter of `scan()` and `run()`. The tests fix it. The command line has no flag for it, because a flag would let a branch dodge the gate.

The ratchet treats the three checks like the others. ADR-077 passed its 2026-09-27 checkpoint without a recorded review, so it enters the baseline as one past-due record. ADR-107 to ADR-118 already carry `review-by` without a matching prose date, so they enter the baseline under `review-by-prose-date`. Both counts can only fall. When ADR-083 reaches 2026-10-19 with no review, `review-by-past-due` fails until the record is fixed. The 2026-11-26 amendment below lists the edits that clear it. It also makes `review-by-past-due` zero-tolerance, so the baseline no longer holds ADR-077 or any other record under it.

Debate log: `.project-toolkit/critique/ADR-073-review-by-amendment-debate-log.md`.

## Amendment 2026-11-26: proposed records need a review-by date

Issue #7638 found 21 `proposed` records with no `review-by` date (gate run at ffc759356, 2026-11-26). `review-by-past-due` could never fire on them, so they never came up for decision. It also found the one past-due record, ADR-077, sitting in the baseline for two months. A baseline entry let a missed review stay missed.

This amends ADR-073 again rather than filing a new record, for the same reason as the 2026-10-13 amendment: the schema stays in one file.

Two rules change, both in `check_adr_lifecycle.py`:

- `proposed-needs-review-by`: a `proposed` record whose `review-by` is absent or `null`. The date is the day the decision must be made. The check is ratcheted: records present when it shipped enter the baseline and can only fall. A malformed value stays a `review-by-format` finding, not this one.
- `review-by-past-due` is zero-tolerance. It is listed in `ZERO_TOLERANCE_CHECKS`. The baseline cannot hold it: `--write-baseline` records it empty and exits 1 while one is live, and a live baseline that lists it is a config error. An overdue record fails every run until one of these edits lands. Set `review-by` to today or later and state that date in the prose. Accept the record and set `review-by` to `null`. Or move the status to `rejected`, `deprecated`, or `superseded`. Holding the review alone does not clear it. A `proposed` record set to `null` fails `proposed-needs-review-by` instead. Hold the review before any of these edits, and record its outcome in the prose. The gate cannot check that a review happened, so a moved date can still skip one.

The clock, not a branch, creates a past-due violation. That is why it blocks every branch instead of only the one that caused it. The cost is that a missed date stops unrelated pull requests. The fix is an edit to the overdue record. Every recovery path edits the prose, so each fix also needs a debate log entry. A reduced panel (architect and critic) is enough for it.

**Amended 2027-01-01:** the gate runs in `pre_pr.py`, and the CI job `pre-pr-gates` runs it on each pull request into `main`. The pre-push hook no longer calls it (ADR-135, Amendment 2027-01-01). The next paragraph is history, but one limit stays: a pull request that was green the day before a date can still merge after it.

The gate runs in the pre-push hook and in `pre_pr.py`. No hosted workflow runs it, the same as every other lifecycle check. So a branch pushed green the day before a date can still merge after it. The next push from any branch then fails until the record is fixed.

When a record moves from `proposed` to `accepted`, its decision date is spent. Set `review-by` to `null`, or to a revisit date that the prose also states (`review-by-prose-date`). An `accepted` record that keeps the old date fails `review-by-past-due` once the date passes.

Alternative rejected: open a follow-up issue when a date passes, and keep the gate green. Issue #7638 allowed it. It was rejected because the issue asks that a missed review not sit at baseline, and an issue can sit unread the same way. Two panel seats preferred it; the debate log records their dissent. Reversal is one line: remove the name from `ZERO_TOLERANCE_CHECKS` and regenerate the baseline.

`implemented-implies-decided` is zero-tolerance too. Issue #7636 (PR #7691) moved 17 shipped records out of `proposed`, including the 11 its baseline held, and emptied that baseline. No record needs grandfathering. A shipped record that reads `proposed` fails every run.

Issues #7636 and #7637 decided or retired 18 of the 21 undated records. Three stay in the baseline (gate run at 8f4f1b981, 2026-11-26): ADR-065, ADR-087, and ADR-124.

This narrows the 2026-10-13 amendment, which called the field optional for every status. For a `proposed` record the date is the day the decision is due, set by the author when the record opens. It is not a revisit deadline read from the prose, so it does not invent one. Phase 3 to 4 enforcement already runs in this gate, so the Phase 1 scope limit above does not apply to it.

Known limits, recorded for the owner's decision:

- The three grandfathered records stay in the baseline until someone dates or decides each one. The ratchet stops growth; it does not drain them.
- An author can clear a past-due record by moving the date without holding the review. No horizon cap or reason field stops that. Review of the record's diff is the only guard.
- Anyone who adds a `proposed` record with a near date chooses the day it starts blocking every branch.

`review-by` stays optional for every status except `proposed`. An `accepted` record with a condition-triggered revisit still carries `null`. `ADR-TEMPLATE.md` and the adr-generator template now default to a `YYYY-MM-DD` placeholder and say the field is required while `proposed`.

Debate log: `.project-toolkit/critique/ADR-073-proposed-review-by-amendment-debate-log.md`.

## Related Decisions

- ADR-072 (JTBD plugin architecture): example of the conditional prose status this schema must preserve in the `## Status` section and triage during backfill.
- ADR-066 (hook fail-open reconciliation): why a CI gate alone does not guarantee drift never occurs.
- `adr-best-practices.md` line 42 (immutability rule, issue #2582 / PR #2586): authorizes the optional `implemented` field this schema defines in the template.
- Issue #2583: origin of this proposal.

## References

- Azure Well-Architected Framework, architecture decision record guidance: <https://learn.microsoft.com/en-us/azure/well-architected/architect-role/architecture-decision-record>
- `adr-tools` supersede flip via `adr new -s`: <https://github.com/npryce/adr-tools>
- alphagov proposal 001, RFCs and ADRs: <https://github.com/alphagov/govuk-design-system-architecture/blob/main/proposals/001-use-rfcs-and-adrs-to-discuss-proposals-and-record-decisions.md>
- arc42 section 9, decision log vs maintained overview: <https://docs.arc42.org/section-9/>
- MADR 4.0.0: <https://adr.github.io/madr/>
