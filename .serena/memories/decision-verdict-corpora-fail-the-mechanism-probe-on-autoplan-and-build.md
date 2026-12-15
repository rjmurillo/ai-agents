# Verdict Corpora Fail The Mechanism Probe On Autoplan And Build

**Category**: eval design, first-principles contradiction
**Source**: 2026-12-15 session, issue #7885 (ADR-130 deferred list). Host
`claude` 2.1.346, target `claude-opus-5-5`, judge `claude-sonnet-5-5`, 3 runs
per case. Every date in this record is UTC.

## The question

Can a move of text into `references/`, made to fit the always-on preamble,
clear the ADR-127 decision 9 evidence gate for `autoplan` and `build` with the
corpora under `evals/skills/`, at a cost the $50 line allows?

## The conventional answer

The comment above `DEFERRED` in `tests/build_scripts/test_always_on_preamble.py`
says a follow-up change adds each deferred skill "with that evidence". ADR-057
Amendment 2026-11-28 says "Each future gated change pays for its runs plus the
noise floor and the probe under the $50 line. The per-run rate is unmeasured."
(`.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:458`).
The $50 line is a trigger, not a cap: "If cumulative monthly cost exceeds $50
or cumulative time exceeds 2 hours, reassess methodology scope." (the same
file, Cost Expectations). The $260 exception of that amendment covers the
migration passes only. These passes were not migration passes, so this record
counts them against the $50 line. Both texts assume the corpus needs the
skill, and that one gated change costs less than $50.

## The first-principles position

The probe passes when the with-skill score beats a plugin copy without the
skill by more than the probe floor (`mechanism_probe` in `_skillopt_trust.py`).
It scores only deterministic graders that are not route graders
(`probe_subset` and `route_only`), so a router skill earns nothing for a
correct route.

- `autoplan` shows the cause in
  [decision-ship-verdict-corpus-does-not-need-the-skill](decision-ship-verdict-corpus-does-not-need-the-skill.md):
  the pass counts per case are the same with and without the skill, so the
  cases measure the model.
- `build` does not fit that cause. Its probe drop is negative: two cases score
  lower with the skill than without it. The cause is not known.

The trust passes are three whole-corpus passes (baseline, second sample,
probe) before any candidate pass, so one gated change costs about four passes.

## The evidence

Surprise: the trust passes alone cost $57.85 for `autoplan` and $65.31 for `build` (2026-12-15), both above the $50 line before a candidate pass, and both probes failed (drop 0.0 against probe floor 0.04, and drop -0.118 against probe floor 0.059).

- `autoplan`, 25 cases, 25 gated, `sel_ratio` 0.8, 20 gated sel cases. Noise
  floor 0.05, valid (s 0.0667, 25 pairs). Probe drop 0.0, probe floor 0.04.
  Two baseline samples scored 0.721 and 0.719. The same 15 cases scored 0 of 3
  in both samples. Receipt: commit `e8e59318c2` (2026-12-15) on branch
  `feat/adr130-autoplan-preamble`, pass `2026-12-15-baseline-1`.
- `build`, 27 cases, 17 gated, `sel_ratio` 0.8, 15 gated sel cases. Noise
  floor 0.0667, valid (s 0.0808, 17 pairs). Probe drop -0.118, probe floor
  0.059. `verdict-BL-H17` and `verdict-BL-T18` scored 0 of 3 with the skill in
  both samples and 3 of 3 without it. `e2e-PT-01` and `e2e-PT-02` scored 0 of
  3 in every pass; the host warned that those cases grant no Write or Bash
  tool. Receipt: commit `60676b481f` (2026-12-15) on branch
  `feat/adr130-build-preamble`, pass `2026-12-15-baseline-1`.
- An earlier `autoplan` attempt at `sel_ratio` 0.4 (10 gated sel cases, target
  `claude-sonnet-5-5`) gave a noise floor of 0.117, above the 0.1 limit in
  `scripts/validation/skill_rewrite_receipt.py` (`FLOOR_MAX`). It cost $22.25
  (2026-12-15). No receipt was written, so only a scratch ledger holds it.
- Cost per pass (2026-12-15): `autoplan` $19.55 (baseline), $19.44 (second sample), $18.47 (probe), $0.39 (oracle and known-bad); `build` $22.26, $24.64, $18.11, $0.30.
- Total spend for the three attempts: $145.41 (2026-12-15), the sum of the `settle` rows in three scratch ledgers, one per eval checkout.
- Each of the 12 deferred skills at `origin/main` `4577734a95` (2026-12-15) needs bytes removed before it can carry the 2,891-byte preamble. The method: add the `always-on-preamble` include after the H1 of one skill template, run `build_all.py`, then run `skill_size.py --ci`, `instruction_bytes.py --ci --base-ref origin/main`, and `tests/skills/skillforge/test_conformance_cli.py`.
  - `orphan-ref-validator`, `push-pr`, `review`, `skill-bootstrap`: the
    rendered file is larger than the 24,576-byte limit of `skill_size.py`.
    This is arithmetic on the file sizes, not a run.
  - `chestertons-fence`: instruction-bytes fixtures F1, F2, and F6 are above
    their ceilings by 2,181, 2,634, and 1,725 bytes.
  - `test`: F1 and F2 are above their ceilings by 2,181 and 2,634 bytes.
  - `security-review`: F5 is above its ceiling by 1,770 bytes.
  - `skill-doctor`, `skillforge`, `skillopt`: the byte and size gates hold,
    but `test_skill_builders_have_no_warnings` fails. The body is about 5,700
    tokens against the 5,000-token budget.
  - `autoplan` counts in all six fixtures and `build` in F1 and F2; neither
    has 2,891 bytes of room.
- Limits: one probe per skill, 3 runs per case, two skills. The edit author
  did not read the case text. The two receipts are on local branches that are
  not pushed: the pre-push hook runs the evidence gate, and a branch with a
  baseline and no candidate pass fails it. The scratch ledgers are not
  committed, so the $22.25 attempt, the second-sample, probe, and oracle
  costs, and the $145.41 total cannot be reproduced from the repository. Each
  receipt holds its baseline cost in `cost_usd`.

## The decision

No candidate pass was run for either skill. The receipt check reads
`trust.probe.passed` from the deciding receipt (`TRUST_PASS_KEYS` in
`skill_rewrite_receipt.py`), and the probe compares the base skill with a
no-skill copy, so a candidate pass cannot change it. Both skills stay in
`DEFERRED`. The candidate edits are kept on local branches
`feat/adr130-autoplan-edit` (commit `7d872450e9`, 2026-12-15) and
`feat/adr130-build-edit` (commit `85a87c4614`, 2026-12-15).

The repository owner decides the next step. Two options, with measured cost:

- Redesign the corpus per skill, as the owner approved for `ship` (D15 Option
  A in the ship record). The owner reads the new cases before a paid pass
  (ADR-057 Amendment 2026-11-28 item 8). At the rates above, four passes cost
  $75 to $90 per skill.
- Keep the skill in `DEFERRED`. This costs nothing. A plugin install that
  runs the skill then gets no always-on preamble from it.

The finding reopens when a corpus exists whose probe passes, or when an
amendment changes what a move into `references/` has to prove.
