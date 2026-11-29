# Review feedback, 90 days

Which review comments on this repository's pull requests ended in a change,
and which of those changes could a skill, a reference file, or a gate make
unnecessary? This directory holds the protocol, aggregate findings, a case set for three
replay experiments, and the measured effect of each prototype. The full
working labels and review text remain outside the committed tree.

It extends `evals/third-party-review-gap/` and does not rebuild it. That
corpus covers bot threads on pull requests #6110 to #7380 and stays frozen.

## Protocol

Written on 2026-11-29, after the counts below and before any thread text was
read. The first commit of this directory holds only this section.

### Data

Read on 2026-11-29 from `rjmurillo/ai-agents` with
`scripts/eval/mine_third_party_review_findings.py --limit 1760`: 227 GraphQL
requests, 931 points. The dump is not committed; it holds comment text.

| Fact | Count on 2026-11-29 |
|---|---|
| Pull requests read (#5402 to #7913) | 1760 |
| Review threads | 5266 |
| Threads a third-party bot opened | 4283 |
| Threads the pull request author's login opened | 983 |
| Threads with an accepting author reply that cites a fix commit | 3421 |

The window is pull requests created on or after 2026-08-31, which starts at
#5433. Rows from #5402 to #5432 are dropped.

The agent account and the maintainer share one login, so a thread that login
opened is counted as `self`, never as human. Git identity cannot prove a human
acted.

### Admission

One rule for every opener. A thread is a finding only when the author's first
reply cites a fix commit, that commit resolves locally, it touches the thread's
path, and it descends from the commit under review. These are the steps of
`_third_party_gap_build.admit`, applied to bot threads and to `self` threads
alike.

### Split

| Split | Pull requests | Use |
|---|---|---|
| `derive` | #5433 to #7380 | Read rows, name opportunities, write changes |
| `heldout` | #7381 to #7913 | Measure only |

The cut is the end of the earlier corpus. No held-out row was mined before
2026-11-29. Held-out rows are labeled with the same brief as derive rows, by a
model that sees no proposal.

### What counts as an opportunity

All three must hold:

1. The same lesson recurs on 3 or more derive pull requests.
2. The gap is open at this branch's fork point: no gate, rule, or skill text
   there already states the lesson or checks it.
3. A deterministic grader can score it. A model judge is advisory only
   (ADR-058).

### Keep rule

At most 3 changes ship. Each one is measured on the held-out split and kept
only when it passes its rule:

- **Static check.** The check, run on the file at the commit under review,
  flags a line within 3 of the thread's line for at least half of the
  held-out findings of its class, where the checks at the fork point flag
  none. Of 20 flags sampled from lines that held-out pull requests added, at
  most 2 are false.
- **Skill, rule, or reference text.** With graders frozen before any scored
  run, the treatment arm passes more held-out cases than the baseline arm, and
  the exact two-sided McNemar test on the discordant cases gives p below 0.05.

A change that fails its rule leaves this pull request and stays here as a
recorded null result.

### Amendment 1 (2026-11-29): small held-out classes

Written after the derive patterns were counted and before any held-out
pattern count was computed or read. The pattern labels for held-out rows
existed on disk; only their enum validity was checked.

"At least half" is not a test when a class has few held-out rows: 2 of 4 and
0 of 4 are both inside one another's 95% interval. So:

- A static check whose class has 10 or more held-out rows is judged by the
  keep rule above, unchanged.
- A static check whose class has fewer than 10 held-out rows is reported as
  `underpowered`. Its held-out counts are printed and decide nothing alone.
  It is kept only when all three hold: it flags at least half of the derive
  rows of its class where the fork-point checks flag none, the false-flag
  sample passes (at most 2 of 20), and it flags at least 1 held-out row when
  the class has any. The derive figure is in-sample, because the check was
  written from those rows, and every table that prints it says so.
- Class membership for scoring is the frozen `pattern` label, narrowed only
  by a mechanical filter stated with the result (for example: the thread
  path is a Python file). No row is dropped from a class after its replay
  result is known.

## Results (2026-11-29)

### Admission funnel

| Step | Derive | Held out |
|---|---:|---:|
| In-window bot or self threads | 3798 | 1446 |
| Accepted by author | 2870 | 1110 |
| Admitted by commit and path checks | 2175 | 885 |
| Distinct PRs with admitted threads | 576 | 156 |

The 3060 admitted threads span 732 PRs. Admission establishes a cited change
on the reviewed path, not that the change was correct or that the thread
caused it. It excludes fixes without a cited, resolvable commit. It also
excludes other human openers and review feedback outside inline threads.

Of the admitted rows, 737 come from the shared author login. This prevents
an automated docs review posted under that login from disappearing from the
corpus. It does not establish human authorship.

### Opportunities by theme

The table counts mutually exclusive model-drafted themes on 2026-11-29.
These are estimates of the distribution of feedback, not verified defect
counts. A separate human labeling pass did not run.

| Theme | Derive | Held out | Total |
|---|---:|---:|---:|
| Documentation and code drift | 776 | 248 | 1024 |
| Unhandled input | 139 | 111 | 250 |
| Contract mismatch | 139 | 47 | 186 |
| Weak or vacuous tests | 132 | 53 | 185 |
| Repository convention | 129 | 50 | 179 |
| State or ordering | 119 | 62 | 181 |
| Sibling path missed | 118 | 55 | 173 |
| Parsing too narrow or broad | 115 | 105 | 220 |
| Platform portability | 94 | 28 | 122 |
| Other categories | 414 | 126 | 540 |
| Total | 2175 | 885 | 3060 |

Documentation drift accounts for 33.5% of all admitted rows, and the theme
remains the largest one in the held-out split. The frozen pattern labels
make this more specific. The following eight prose-related classes together
cover 854 derive rows on 352 PRs and 285 held-out rows on 99 PRs on
2026-11-29:

| Pattern | Derive | Held out |
|---|---:|---:|
| Doc misstates code | 247 | 60 |
| Doc contradicts itself | 168 | 76 |
| Stale reference after change | 109 | 21 |
| Overbroad claim | 93 | 34 |
| Unrunnable example | 80 | 40 |
| Stale count or locator | 63 | 28 |
| Exit-code doc drift | 49 | 13 |
| Wrong citation | 45 | 13 |

### Intervention priorities

Rank by recurrence, existing coverage, and whether evidence can establish
that the intervention catches the original problem.

| Rank | Opportunity | Direction |
|---|---|---|
| 1 | Documentation claims and contradictions | Check changed claims against concrete source behavior, including claims elsewhere in the same document. Extend the existing doc-accuracy process before adding a gate. |
| 2 | Test quality | Make tests demonstrate a failing case for each claimed behavior. Require an independent expected result, not a copy of the implementation. |
| 3 | Sibling paths and parsing scope | Enumerate callers and supported forms when changing a contract. Test each affected form, plus one unaffected form. |
| 4 | Process-global test state | Scope import-path changes to a fixture or restore them after import. Measure a narrow static check before adding it to pre-flight. |
| 5 | Text-read error handling | Test malformed text as well as missing files when a CLI promises a controlled input-error result. |

Ranks 1 to 3 describe execution gaps as well as possible gaps in guidance.
For example, the fork-point doc-accuracy checker already compares literal
exit-code sets; its numeric comparison cannot prove whether a prose
explanation of a numeric code is true. Existing guidance in
`templates/rules/canonical-source-mirror.md` calls for reading the body of a
cited component. Repeating that requirement in every skill has no measured
benefit. The earlier `evals/third-party-review-gap/` experiment found a
measurable benefit from explicit I/O portability checks but no reliable gain
from a broader reviewer prompt. Reuse the existing checks and measure
execution before adding more prompt text.

### Historical replay of proposed changes

The following experiments use the checked-in `replay-cases.jsonl`. Each case
points to the reviewed commit and line. The runner reads source from git and
parses it; it does not run historical scripts. The line window is 3 lines,
as specified above. The baseline for A and B is the fork-point I/O
portability source scanner; the baseline for C is the fork-point R1
exit-code check on changed prose and changed Python files. These are
specific comparisons, not a replay of the entire pre-flight sequence.

| Prototype | Derive baseline | Derive candidate | Held-out baseline | Held-out candidate | Decision |
|---|---:|---:|---:|---:|---|
| A: direct module-level `sys.path` change | 0/13 | 6/13 | 0/4 | 1/4 | Null: derive recall below half; held out underpowered |
| B: `read_text` with a file-error handler but no text-error handler | 0/9 | 6/9 | 0/4 | 3/4 | Null: held out underpowered; false-flag sample incomplete |
| C: R1 also indexes explicit unchanged script paths | 0/49 | 0/49 | NOT RUN | NOT RUN | Null: zero derive hits |

All ratios describe the replay on 2026-11-29. Derive recall is in-sample.
`replay-results.json` contains the runner output. All source reads for the
scored cases succeeded. Prototype A detects only direct module-level
expressions, so it misses calls under a module-level conditional and calls
inside helpers. Prototype B detects syntax, not the full error contract. It
can flag intentional propagation to an outer boundary. A limited sample of
held-out added lines from tests and eval tooling covered 94 readable file
revisions, with one unavailable revision, and found only three candidate
flags on 2026-11-29. The requested 20-flag precision check did not complete.
Prototype C changes the code index, not the comparison itself. Many derive
exit-code findings describe the meaning of a return value rather than an
incorrect numeric set. None of the three prototypes clears the keep rule.

Review of PR #7922 on 2026-11-29 found three fidelity gaps in prototype C:
zero-length hunks, script mentions on unchanged lines, and suppressed Python
parse errors. The corrected replay includes deletion neighbors, reads explicit
mentions from the full document, and reports parse failures as unavailable.
Its derive result remains 0/49 in both arms, with no unavailable cases.

No new production gate, shipped skill text, or always-on instruction changes
in this PR. The change is the repeatable feedback intake and replay process.
This avoids treating an unproved reviewer prompt or a noisy new gate as an
improvement. A future evaluation of author-side claim checks needs frozen
behavioral graders and independent held-out tasks. A model-based treatment,
the complete citation/date gate replay, and the false-flag audit did not run.

### Reproduction

A normal clone can lack historical review commits, even when main contains
all squash merges. Fetch the PR head objects for the case set before
running the replay. Do not substitute PR heads for the pinned case commits.

```bash
uv run python - <<'PY'
import json
import subprocess
from pathlib import Path

cases = [json.loads(line) for line in Path(
    'evals/review-feedback-90d/replay-cases.jsonl'
).read_text(encoding='utf-8').splitlines()]
prs = sorted({row['pr'] for row in cases})
subprocess.run(['git', 'fetch', '--no-tags', 'origin',
                *(f'refs/pull/{pr}/head' for pr in prs)], check=True, timeout=300)
PY
uv run python -m scripts.eval.replay_review_feedback_checks
```

The runner addresses the reviewed commit and merge base by SHA. If the fetched
heads no longer contain a case commit, that case remains unavailable. The
runner reports unavailable cases and exits nonzero if a source read or parse
fails.

Compare the result with `replay-results.json`. The baseline checker source
comes from the initial study checkout, commit `df26bfb7520b4dd61cf3fc7375280ec6d0bb7be0`
(2026-11-29). The runner pins SHA-256 fingerprints for `same_pr.py` and
`io_portability_rules.py` in `BASELINE_DIGESTS`. It exits 2 if either checker
changes or if it cannot read the case input. The exit-code experiment has
positive and negative control tests for both arms.

The corpus builder accepts a mined dump and labels in a private output
directory. It joins labels by URL and by key, preserving labels carried from
the earlier corpus. The original working files `dump.json`, `labels.jsonl`,
and `findings.jsonl` remain under `.project-toolkit/scratch/review-feedback/`
in the working checkout. The checked-in cases contain only replay coordinates
for the three experiments, not comment text or the full set of review labels.

To import a batch of model labels, use the JSONL produced by `--label-input`
as the identity map. Read the response array from the label or pattern brief.
Check that every input `id` occurs exactly once in the response and that no
extra `id` occurs. Copy the input row's `url` into the corresponding response
object. Merge the label and pattern objects by `url`, preserving fields that
the new batch does not supply. Write one JSON object per line to `labels.jsonl`
in the private output directory. Reject invalid enum values before import.
Do not put the input comment text or author replies in the label file.

```bash
uv run python scripts/eval/build_review_feedback_corpus.py \
  --dump .project-toolkit/scratch/review-feedback/dump.json \
  --out-dir .project-toolkit/scratch/review-feedback --check
uv run pytest tests/eval/test_review_feedback_corpus.py \
  tests/eval/test_review_feedback_corpus_cli.py \
  tests/eval/test_replay_review_feedback_checks.py -q
```

The earlier corpus is unchanged. Label briefs are frozen separately to make
future coding passes comparable. The case set and replay results are the
reproducible evaluation deliverables; the aggregate model labels are an
exploratory measurement, not a calibrated benchmark.
