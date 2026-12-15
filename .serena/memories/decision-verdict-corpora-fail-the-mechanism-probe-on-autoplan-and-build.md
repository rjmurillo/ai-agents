# Verdict Corpora Fail The Mechanism Probe On Autoplan And Build

**Category**: eval design, first-principles contradiction
**Source**: 2026-12-15 session, issue #7885 (ADR-130 deferred list). Host
`claude` 2.1.346, target `claude-opus-5-5`, judge `claude-sonnet-5-5`, 3 runs
per case.

## The question

Can a move of text into `references/`, made to fit the always-on preamble,
clear the ADR-127 decision 9 evidence gate for `autoplan` and `build` with the
corpora under `evals/skills/`, inside the $50 line?

## The conventional answer

The comment above `DEFERRED` in `tests/build_scripts/test_always_on_preamble.py`
says a follow-up change adds each deferred skill "with that evidence". ADR-057
Amendment 2026-11-28 says "Each future gated change pays for its runs plus the
noise floor and the probe under the $50 line. The per-run rate is unmeasured."
(`.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:458`).
Both assume the corpus needs the skill, and that one gated change costs less
than $50.

## The first-principles position

The cause is the one in
[decision-ship-verdict-corpus-does-not-need-the-skill](decision-ship-verdict-corpus-does-not-need-the-skill.md):
a case that gives the facts and the allowed labels in its prompt measures the
model, not the skill. The probe scores only deterministic graders that are not
route graders (`probe_subset` and `route_only` in `_skillopt_trust.py`), so a
router skill earns nothing for a correct route. The trust passes are three
whole-corpus passes (baseline, second sample, probe) before any candidate
pass, so the price of one gated change is about four passes.

## The evidence

Surprise: the trust passes alone cost $57.85 for `autoplan` and $65.31 for
`build`, both above the $50 line before a candidate pass. Both probes failed:
drop 0.0 against floor 0.04 for `autoplan`, and drop -0.118 against floor 0.059
for `build`.

- `autoplan`, 25 cases, 25 gated, `sel_ratio` 0.8, 20 gated sel cases. Noise
  floor 0.05, valid (s 0.0667, 25 pairs). Two baseline samples scored 0.721
  and 0.719. The same 15 cases scored 0 of 3 in both samples. The pass counts
  per case were the same with the skill and with a plugin copy that has no
  `skills/autoplan`. Receipt: commit `e8e59318c2` (2026-12-14) on branch
  `feat/adr130-autoplan-preamble`, pass `2026-12-15-baseline-1`.
- `build`, 27 cases, 17 gated, `sel_ratio` 0.8, 15 gated sel cases. Noise
  floor 0.0667, valid (s 0.0808, 17 pairs). `verdict-BL-H17` and
  `verdict-BL-T18` scored 0 of 3 with the skill in both samples and 3 of 3
  without it. `e2e-PT-01` and `e2e-PT-02` scored 0 of 3 in every pass; the
  host warned that those cases grant no Write or Bash tool. Receipt: commit
  `60676b481f` (2026-12-14) on branch `feat/adr130-build-preamble`, pass
  `2026-12-15-baseline-1`.
- An earlier `autoplan` attempt at `sel_ratio` 0.4 (10 gated sel cases, target
  `claude-sonnet-5-5`) gave a noise floor of 0.117, above the 0.1 limit in
  `scripts/validation/skill_rewrite_receipt.py` (`FLOOR_MAX`). It cost $22.25.
- Total spend for the three attempts: $145.41 (2026-12-15). The figure is the
  sum of the `settle` rows in three scratch ledgers, one per eval checkout.
  Those ledgers are not committed. Per pass, `autoplan` cost $19.55 (baseline),
  $19.44 (second sample), $18.47 (probe), and $0.39 (oracle and known-bad).
  `build` cost $22.26, $24.64, $18.11, and $0.30. Each committed receipt holds
  the baseline figure in `cost_usd`.
- Each of the 12 deferred skills needs bytes removed before it can carry the
  2,891-byte preamble. Measured with the include alone at `origin/main`
  `4577734a95` (2026-12-15):
  - `orphan-ref-validator`, `push-pr`, `review`, `skill-bootstrap`: the
    rendered file is larger than the 24,576-byte limit of `skill_size.py`.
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
  did not read the case text, so the cause of the two `build` cases that the
  skill lowers is not known.

## The decision

No candidate pass was run for either skill: its result cannot change the
probe finding. Both skills stay in `DEFERRED`. The candidate edits are kept on
branches `feat/adr130-autoplan-edit` (commit `7d872450e9`, 2026-12-14) and
`feat/adr130-build-edit` (commit `85a87c4614`, 2026-12-14). The `ship` skill
cleared the same finding with a corpus redesign that the owner approved first
(D15 Option A in the ship record). That decision is open for these skills.
One whole-corpus pass cost $18 to $25 here, so one gated change on these
corpora costs about four times that.
