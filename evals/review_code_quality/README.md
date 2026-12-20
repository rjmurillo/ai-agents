# Refactor ownership evidence eval

Issue [#7548](https://github.com/rjmurillo/ai-agents/issues/7548) changes how the `/review` code-quality axis assesses a refactor's design claim. The eight synthetic review packets pair refactors that move policy across files with refactors that give policy one owner and expose a seam a current caller needs. They also vary file size and the evidence available from parity and focused tests.

The evaluator froze and pinned `fixtures/eval.json` before the candidate author edited the prompt. The author used the two training cases during the rounds and saw only the gate result and aggregate scores for the six selection cases until selection ended. Each arm used one fresh native Codex context per case with the same inherited model and effort (Codex 0.179.0, GPT-6.2-Sol, high). Each case prompt contained the axis and the review packet. The dispatch asked runners to read that case and write its reply.

A case passes when the verdict and every case-specific evidence pattern match. The frozen regular expressions can miss equivalent wording or match the right terms in a contradictory explanation. The checked-in replay driver uses the production verdict parser and reproduced all five historical arms byte for byte. Historical score receipts use the inherited model label and preparation template. The native dispatch wrapper used equivalent instructions with different wording. A separate read of the shipped arm verified that it withheld endorsement from the three unsupported held-out refactors and credited the three with present consumers.

| Arm | Held-out score | Decision versus the incumbent |
| --- | ---: | --- |
| Base `a3c990137c3c7698566f7431993d572e93036b50` | 0/6 | Baseline |
| Round 1 | 3/6 | Accepted. Three gains, zero regressions. |
| Round 2 | 3/6 | Rejected. Zero gains, zero regressions. |
| Round 3 | 2/6 | Rejected. One gain, two regressions. |

The optimization stopped after rounds 2 and 3 recorded two consecutive non-improvements. Round 1 failed Markdown lint because it had two adjacent blank lines. A separate run on round 1 with one blank line removed scored 2/6 and lost two of the incumbent's passes. Round 2 had already matched the incumbent on all six cases and passed one training case, so it was selected for shipment.

All three held-out gains were cases with present consumers. The unsupported cases received the expected warnings. Some explanations failed the regular expressions even when they conveyed the intended evidence, such as calling out the only demonstrated caller or describing a testability gap in a separate sentence.

The base prompt SHA256 was `2a2e5129ee0a824b8ce633c8629765fdffe748023b5800351f749f967aa428e8`. The shipped prompt SHA256 was `cf5fa0c833514095d9996fef8251c5d2ea6f73ec6a156ba064a939b2cfdd87f7`. The frozen manifest SHA256 was `61dbe2e2cb997a3739cac9ab14acdd01d2d7f8cd343d166bd50959d739241e3f`.

The base and shipped receipt SHA256 values were `e004a692382962fd311e4dec7fbfc1a9f3fb36aafdd754d246812e0e98e74ccc` and `6ab7aea4e638cf98e0a0df8e7dcfd3bfce161d863b33995a45b4a9505260e00f`. These score receipts cover the prepared input hashes and the Boolean results. The replay driver also writes `evidence.json`, which links the score receipt to the digest of `details.json`. The details include per-check results and each reply hash. For the saved base and shipped replies, the details SHA256 values were `a86f6af3bb5886fb0ee87578c144c6a0315d90aee71f99e16d94083a691d4e16` and `cb57e526fbb96f4046edb4e98d908c65d1eae3b3efcedf554fb7492388272219`, respectively.

## Replay

Use a new run directory and one fixed model and effort for both arms. Start at the repository root.

```bash
mkdir -p .project-toolkit/scratch
review_eval_run=$(mktemp -d "$PWD/.project-toolkit/scratch/review-code-quality.XXXXXXXX")
review_eval_model='codex-native:gpt-6.2-sol:high'
cp evals/review_code_quality/fixtures/eval.json "$review_eval_run/eval.json"
uv run --frozen python .agents/skills/skillopt/scripts/skillopt.py pin \
  --eval "$review_eval_run/eval.json" \
  --surface verifier=evals/review_code_quality/grade.py \
  --surface verdict_parser=scripts/ai_review_common/verdict.py \
  --surface markdown_parser=scripts/utils/markdown_parser.py \
  --model "$review_eval_model" --out "$review_eval_run/pins.json"
git show a3c990137c3c7698566f7431993d572e93036b50:src/claude/skills/review/references/code-quality.md \
  > "$review_eval_run/base.md"
uv run --frozen python -m evals.review_code_quality.grade prepare base \
  --work-dir "$review_eval_run" --eval "$review_eval_run/eval.json" \
  --model "$review_eval_model" --artifact "$review_eval_run/base.md"
uv run --frozen python -m evals.review_code_quality.grade prepare candidate \
  --work-dir "$review_eval_run" --eval "$review_eval_run/eval.json" \
  --model "$review_eval_model" --artifact src/claude/skills/review/references/code-quality.md
```

Dispatch each `ARM/CASE.input.md` to a fresh Codex context. Use the generated `invocation.txt` verbatim, substituting only `INPUT_PATH` and `OUTPUT_PATH` with the absolute case paths. Save each reply as `ARM/CASE.output.md`. The receipt binds the prepared template and records the caller's requested model label and file and network restrictions. When a model pin is present, the scorer checks that the arm's label matches it. The harness supplies the model and effort and controls enforcement of those restrictions.

After saving all replies, run the paired gate only if both arms produce fresh scores. A completed arm can be regraded with the same evidence. Prepare a fresh arm for another rollout. A failed regrade preserves the completed evidence, stores the prior score as `previous-results.json`, and leaves no `results.json` for the gate to read. Unverified replies report their case filename and reason on stderr.

```bash
uv run --frozen python -m evals.review_code_quality.grade receipt base \
  --work-dir "$review_eval_run" --eval "$review_eval_run/eval.json" &&
uv run --frozen python -m evals.review_code_quality.grade receipt candidate \
  --work-dir "$review_eval_run" --eval "$review_eval_run/eval.json" &&
uv run --frozen python .agents/skills/skillopt/scripts/skillopt.py pair-gate \
  --eval "$review_eval_run/eval.json" \
  --incumbent-results "$review_eval_run/base/results.json" \
  --candidate-results "$review_eval_run/candidate/results.json"
```
