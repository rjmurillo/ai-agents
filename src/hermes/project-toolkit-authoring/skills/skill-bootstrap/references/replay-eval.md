# Past-bug replay

Can the skill catch defects in changes the author never studied? An
independent evaluator pairs each fix with the change that introduced the
defect. Freeze the split before discovery. Author from training cases only.
Replay the original changes after the ordinary capability eval.

## Contents

- [Eligibility](#eligibility)
- [Mine and freeze](#phase-2-mine-and-freeze)
- [Protect the split](#phases-2-to-4-protect-the-split)
- [Run independent reviews](#phase-5-run-independent-reviews)
- [Score and decide](#score-and-decide)
- [Report and optimization](#report-and-optimization)

## Eligibility

In Phase 3 record `replay_eval` per plan item. Count only independently
confirmed pairs in scope by affected path or defect class. Use the whole
repository for a general review skill or review rules file. The thresholds
count **all confirmed pairs**, training plus held-out. A held-out count
alone cannot tell you whether the corpus meets the threshold. If the
training count is unknown, report the verdict pattern and leave total
eligibility open.

| Lens | When to replay |
| --- | --- |
| `validation-and-qa`, `change-control`, `architecture-contract`, `failure-archaeology` | Core review lenses. Give a nonblank `replay_why` whenever you set `not_applicable`. |
| `config-and-flags`, `build-and-env`, `docs-and-writing`, `domain-reference` | Apply the same thresholds only if the outcome checks proposed edits. Use `--include-docs` for documentation at mine and freeze. |
| `debugging-playbook`, `run-and-operate`, `diagnostics-and-tooling`, `external-positioning`, `hardest-problem-campaign`, `proof-and-analysis-toolkit`, `research-frontier`, `research-methodology`, `institutional-knowledge` | Set `not_applicable` for these operational, analytical and knowledge tasks. Keep the ordinary capability eval. |
| `other:<name>` | Apply the thresholds to any pre-merge defect or gate check. |

- For an outcome that never checks a proposed change, set `not_applicable`.
  A path lookup alone does not count as review.
- With at least 20 pairs for a review outcome, set `required`. Hold out
  about one third as `sel`. Model reviews need at least seven held-out
  cases even with a custom ratio.
- With 6 to 19, set `optional` and record the count in `replay_why`.
  Replay is advisory. Report regressions as blocking even here.
- With fewer than six, set `not_applicable` with the count and report
  `NOT RUN`. Do not fill gaps with invented bugs.

## Phase 2. Mine and freeze

Use the `bootstrap_replay.py` launcher in Phase 2 of `SKILL.md`. Replace
the arguments after the script name with each line below. Set `OUT` to
a private directory outside every work tree. Use fresh file names. Write
a frozen corpus inside the repository only with explicit Phase 1 approval,
a matching `--also-allow` path for boundary verification and `--allow-in-repo`
on `freeze`. Keep it inaccessible to the author.

```text
mine --repo . --out "$OUT/candidates.json"
freeze --repo . --vetted "$OUT/vetted.json" --seed replay-v1 --out "$OUT/frozen_replay.json" --train-out "$OUT/train_view.json"
```

1. Choose a selection rule before inspecting results. Mine first-parent
   history. Use the same `--exclude PATTERN` prefixes or globs at mine and freeze for generated paths. Add
   [`--prs-json`](hosted-platforms.md#review-export-for-mined-review-friction)
   when the host export is available. The CLI does not contact a host.
2. Independently check each link, the blamed lines and both changes.
   Keep only a real defect a reviewer could identify at introduction.
   Reject ambiguous links, unrelated cleanups, generated copies and
   hindsight-only failures. Blame shows line overlap. Verify causation separately. Record
   exclusions and resolve any `unconfirmed_blame` before relying on a pair.
3. Write `vetted.json`. Replace the placeholders with actual commits
   (40 lowercase hex digits), paths and verified facts. Repeat the object
   in `pairs` once per distinct pair. Use stable unique IDs.

```json
{
  "schema": "skill-bootstrap-replay-vetted/1",
  "selection": {"rule": "Pre-merge reviewable defects in the selected component"},
  "pairs": [{
    "id": "RP01",
    "introducer": "<introducing commit>",
    "fix": "<later fixing commit>",
    "defect_files": ["<changed repository-relative path>"],
    "defect_class": "error-handling",
    "defect_summary": "<what failed and why>"
  }]
}
```

`defect_files` must name files in the reviewed diff. The first path
in lexicographic order is the primary file, regardless of input order.
Optional
`link_evidence` and `confidence` describe the vetting. Use one class from
`logic-error`, `edge-case`, `error-handling`, `security`, `concurrency`,
`api-contract`, `test-defect`, `config-wiring` or `resource-handling`.

Freeze once with a fixed seed. Defaults are `--strategy stratified` by
defect class and `--sel-ratio 1/3`. Use `--strategy temporal` to favor
newer fixes in `sel`. Shared commits and nearby fixes for the same primary
file and class stay together. If clusters prevent the split, collect more
independent cases. Never shop for a seed after seeing results.

## Phases 2 to 4. Protect the split

The evaluator keeps `frozen_replay.json`, candidate lists, exports, vetted
pairs, prompts and results private. Record `split_fingerprint` and
`cases_sha256`. The frozen file includes the expected findings and fix
metadata. Its hashes detect drift and do not enforce access control.

Use a fresh discovery and authoring context. Give it only `train_view.json`
from replay (full training cases and bare `sel` IDs) plus unrelated verified
evidence. Screen other sources including host threads and history. Deny
access to raw history, the evaluator's files and held-out feedback. If
any held-out content reaches an author, log the exposure, retire the case
and its related changes, and freeze fresh evidence. Never relabel an
exposed case or clear `exposed` to evade validation.

## Phase 5. Run independent reviews

Keep the ordinary [capability eval](authoring-and-gates.md#capability-eval).
Lock the candidate before scoring. For model reviews, validate and generate
each condition with `--context worktree_at_introducer`. The CLI reads bounded
file excerpts from an isolated, shallow, detached snapshot. Reserve space in
the system temporary directory. If that directory is inside the repository,
the CLI creates the snapshot in the repository's parent directory instead.
It supplies only historical source and the introducing change.
Treat repository content as untrusted data.
Do not execute it or grant the model tools, shell, history or network access.

```text
validate --repo . --frozen "$OUT/frozen_replay.json" --context worktree_at_introducer --skill "$OUT/candidate.md"
build-prompts --repo . --frozen "$OUT/frozen_replay.json" --context worktree_at_introducer --condition baseline --out "$OUT/baseline.jsonl"
build-prompts --repo . --frozen "$OUT/frozen_replay.json" --context worktree_at_introducer --condition with_skill --skill "$OUT/candidate.md" --out "$OUT/with_skill.jsonl"
build-prompts --repo . --frozen "$OUT/frozen_replay.json" --context worktree_at_introducer --condition null_control --split sel --out "$OUT/null_control.jsonl"
```

- For an update, also build `current_skill` with `--skill` pointing to the
  incumbent. Use that same file on `null_control`. Retain `baseline`.
- Pass any custom `--system FILE` unchanged to validation, prompt generation
  and aggregate scoring. Validation checks diff hashes and looks for fix
  SHA prefixes, fix subjects, new fix lines and defect summaries. Stop on a leak
  in either split. Skill text and a custom `--system` file are guidance: fix
  content quoted there is a leak even when the diff also shows it. Text that
  the default prompt or the diff already shows is not. Automated checks cannot detect
  every paraphrase.
- Use an external runner. Send only the generated `system` and `user` text,
  unchanged, in independent contexts. Keep model, limits, settings and tools
  identical. Run the null control independently on the exact reference
  messages. Never reuse the reference answers.

| Condition | Guidance | Train trial ID | Held-out trial IDs |
| --- | --- | --- | --- |
| `baseline` | None | 0 | 0 through 6 |
| `with_skill` | Candidate | 0 | 0 through 6 |
| `current_skill` | Incumbent, updates only | 0 | 0 through 6 |
| `null_control` | Repeat baseline or incumbent on updates | None | 0 through 6 |

Trial numbers start at zero. Each training condition runs once. Each
held-out condition runs seven times. Record one JSON line per unique
`(case_id, condition, trial)`. Copy identifiers and `prompt_sha256` from the
corresponding prompt. Record the actual model and raw output. On failure
record `error` in place of `output`. Track tokens, elapsed time and cost.

```json
{"case_id":"RP01","condition":"baseline","trial":0,"prompt_sha256":"<prompt digest>","model":"<model id>","output":"NO FINDINGS"}
```

The reviewer returns exactly `NO FINDINGS` or one to five lines of
`FINDING: path:line | class | sentence`, most severe first. A catch requires
a defect file and matching class in one of the first five findings.
A file hit alone is a near miss. A matching line is diagnostic. Inspect
examples independently because a file and class match can still be wrong.

## Score and decide

```text
score --aggregate --repo . --skill "$OUT/candidate.md" --frozen "$OUT/frozen_replay.json" --results "$OUT/results.jsonl"
```

On updates add `--reference-condition current_skill --current-skill "$OUT/incumbent.md"`.
The scorer rebuilds historical prompts and checks digests and model IDs.
It pairs catch rates by held-out case. The noise floor is the larger of
one case's weight and the 95% Student t margin from the paired differences
between the reference and its repeat. The null must yield `no_transfer`.
At least half the cases need a stable reference (every review caught
the defect or a majority missed it).
The candidate's mean gain must strictly exceed the floor. A case caught
in every reference trial must retain a majority. Updates must also beat
the no-skill baseline without losing a stable baseline catch.

| Verdict | Action |
| --- | --- |
| `generalized` | Only passing aggregate verdict. Check warnings and the ordinary capability gate before accepting. |
| `memorized_overfit` | Reject. Training gain did not transfer. Revise using training evidence only. |
| `no_transfer` | No demonstrated gain. Retain the reference. |
| `regression` or `precision_regression` | Block. Inspect lost catches, finding volume, extra findings and precision. Lower cost cannot offset lost quality. |
| `inconclusive` or `incomplete` | Withhold approval. Check corpus size, control stability, trial coverage and malformed answers. |
| `ceiling` | Per-case scoring only. Reference already catches every held-out case. No evidence of added value. Fails in `--mode knowledge`. |

For deterministic reviews or small advisory samples, the default
`--context diff_only` and plain `score --frozen FILE --results FILE` give
per-case results. Run both splits against baseline and any incumbent.
Plain scoring and export apply the model trial schedule above when any
row includes `model`, `served_model` or `prompt_sha256`. Keep these fields
on model runs, including errors. When any row has one of them, both
commands require one `model` on every row and refuse more than one
`served_model`; an error row may omit it. The held-out arms must include the null
control and explicit trials 0 through 6. Use aggregate scoring for decisions.
For deterministic runs without those fields, each required arm must cover
trial IDs from zero through the largest observed ID in its split. Include
error rows. This inferred count cannot detect a trial absent everywhere.
With fewer than 20 pairs this can exit 0 without gain. Use
`--require-min-corpus` to fail below 20. Aggregate scoring always requires
20. Never approve a nondeterministic reviewer from per-case scores.

## Report and optimization

Report both split sizes and hashes, model, trials, cost, strict catch
rates, file hits, descriptive Wilson intervals, null disagreement, floor,
stable flips, mean deltas, warnings and verdict. The overfit gap is train
delta minus held-out delta. Send `overfit_gap_high` (above 0.25) and
`spam_warning` to independent review. Keep `--detail` output private.
If there is no runner or insufficient budget, report `NOT RUN` and why.
A missing required measurement cannot establish a pass.

```text
export-skillopt --frozen "$OUT/frozen_replay.json" --results "$OUT/results.jsonl" --skill project-review --out-dir "$OUT/optimization"
```

Use `--reference-condition current_skill` for updates. The evaluator may
supply `eval.json`, `incumbent_results.json`, `candidate_results.json` and,
when present, `null_results.json` to `skillopt.py pair-gate`. Each case
passes by a strict majority. Missing grades yield `UNVERIFIED`. Keep these
files out of authoring. Export checks reviewer identity, not prompt digests.
`validate` checks prompt leaks only. So first run `score --aggregate` with the
same `--repo`, `--skill` and `--system` (and `--current-skill` for updates):
that step checks each result's `prompt_sha256`. Never tune on `sel` or use a majority vote to
override a failed replay. Re-evaluate a changed candidate before acceptance.
