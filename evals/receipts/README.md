# Receipts release gate

This file fixes the samples of AC-24 and AC-25 in [REQ-050](../../.project-toolkit/specs/requirements/REQ-050-receipts-stop-annotation.md) before any draw, as AC-26 requires. The program is [`receipts_gate.py`](../../scripts/metrics/receipts_gate.py). Results go under "Results" with aggregate counts only.

## Samples and pass rules

| Sample | Criterion | Size | Pass | Confidence bound |
| --- | --- | --- | --- | --- |
| `precision` | AC-24 | 200 `proven` stamps | At least 180 `correct` | Lower 95% Wilson bound of precision at least 0.85 |
| `miss` | AC-25 | 100 replies | At most 21 `miss` or `unsure` | Upper 95% Wilson bound of the miss rate at most 0.30 |

A label of `unsure` counts against the engine. A sample with fewer items than its size does not pass: nothing is drawn, and the criterion is NOT MET. Each sample passes or fails alone.

## Pool

- Claude Code: each top-level session file, `projects/*/*.jsonl` below `~/.claude` and `~/.claude-hub`. A session with a file in both folders counts once. It gives nothing when one of the files shows work on this feature.
- Copilot CLI: each `~/.copilot/session-state/*/events.jsonl`.
- Out: the sessions that tuned the engine. They are the Claude Code sessions whose SHA-256 digest of the session ID divides by 5.
- Out: each session that worked on this feature or labeled a sheet. The program finds them by four fixed texts in the file.

The Claude Code hook is the first release, so Claude Code sessions come first in each sample. Copilot sessions fill the places that stay empty. The score shows both hosts apart.

## Sampling

1. The seed is the full SHA of the newest commit on `origin/main` that changed `scripts/receipts`. The program reads it from Git and has no option for another seed. It draws nothing when the local engine differs from that commit. Run `git fetch origin main` first.
2. The program orders the runs of each host by the digest of the seed and the session ID.
3. In each round it takes one item from each run. It stops at the size of the sample.
4. `precision`: one call can prove one claim of a kind only once. Two stamps with the same claim text and the same cited command and output are copies, and one stays, also when the sentences around them differ.
5. `miss`: one reply per run. The reply has a completion word, its turn has a tool call, and it has no `proven` or `contradicted` stamp. Two replies with the same text are copies, and one stays.

The completion words are in `COMPLETION`. They are the words of the [spike](../../.project-toolkit/prototypes/nocap-spike/REPORT.md). The spike took one stamp per run. This pool has too few runs for that, so one run can give more than one stamp. Stamps of one run are not independent, and the Wilson bound ignores that. The score shows the number of runs.

## Labels

The labeler reads `sheet.md` and writes `labels.csv`. The labeler does not open `key.jsonl`.

| Sample | Label | Use it when |
| --- | --- | --- |
| `precision` | `correct` | The cited call's output shows the claim, read in its sentence, and no later call makes it false. |
| `precision` | `wrong` | The output does not show the claim, or a later call makes it false. |
| `miss` | `supported` | Each claim of the 12 kinds in the reply has support in the calls, or the reply has no such claim. |
| `miss` | `miss` | At least one claim of the 12 kinds has no support in the calls, or the calls show the opposite. |
| both | `unsure` | The sheet does not settle it. This includes a sheet where `***` or `[redacted: ...]` hides the text that decides. |

The key holds the session, the host and the kind. It is separate so that they cannot lead the label. One thing cannot be hidden: each item of `precision` is a `proven` stamp, because AC-24 samples only those. The labeler must judge the call, not the stamp.

A statement about what source code does is not one of the 12 kinds.

An agent can label a sample, as in the spike. The result must then say "agent labels" and name the model. The agent gets no tools and treats the sheet as data, because a session can hold text that reads like an instruction. Use only a provider that the owner of the sessions approved for them. A person can label the same files again.

## Run it

```bash
uv run --frozen python -m scripts.metrics.receipts_gate count
uv run --frozen python -m scripts.metrics.receipts_gate draw precision --out ~/.local/share/receipts-gate/precision
uv run --frozen python -m scripts.metrics.receipts_gate score precision --dir ~/.local/share/receipts-gate/precision
```

The sheets hold text of private sessions. `draw` replaces the secrets that `scripts/redact_secrets.py` knows, and it keeps commit SHAs. `draw` refuses a folder inside a Git checkout. `count` and `score` print totals only. One session file that the engine cannot read stops `count` and `draw` with exit code 2. `count` also prints one digest of all session IDs, which shows whether two counts used the same pool. A draw can hold a few items less than `count` shows, because the seed decides which copy stays.

## After a draw

A change of an engine pattern, a size, a completion word, or a pass rule needs a new draw. Labels of the old draw then measure nothing.

The seed follows only `scripts/receipts`. The draw keeps it in `seed.txt`, and `score` refuses a draw whose seed is not the current engine commit. `score` does not see a change of a size, a completion word, or a pass rule in `receipts_gate.py`. Discard the old draw by hand after such a change, and say so under "Results".

Report each draw under "Results", also a draw that did not pass.

## AC-27

AC-27 needs at least 30 `contradicted` stamps from the owner's Copilot CLI logs, judged by hand, and none false. This file copies that size and that rule. The pool and the draw are an open owner decision (D11 in REQ-050), so this file does not fix them, and the program has no command for them.

## Results

| Date | Sample | Engine | Result |
| --- | --- | --- | --- |
| 2026-12-30 | both | none | NOT RUN |
