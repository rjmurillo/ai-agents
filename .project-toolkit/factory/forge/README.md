# The Forge

The Forge stores how a model pick, a skill, or an agent behaved in a named
window. A fidelity test fetches one of these baselines and grades a later run
against it. Issue: [#8535](https://github.com/rjmurillo/ai-agents/issues/8535).

## Fetch a baseline

```bash
uv run python -m scripts.forge get --kind skill --name review --at 2026-12-26
uv run python -m scripts.forge get --kind model --name claude-opus-5-6 --effort high --at 2026-12-26
uv run python -m scripts.forge list
```

`--at` returns the version with the latest window that ended on or before that
date. Exit code 1 means the baseline exists and is not gradeable. Exit code 2
means there is none, or the input is wrong.

The answer is settled when a stored window ends on or after `--at`. For a later
date the next build can change it, and `get` says so on stderr. Pin the digest
in either case.

In a test, call `Forge(DEFAULT_STORE).baseline(subject, at)` and pin
the digest. `tests/forge/test_forge_fidelity.py` is the working example.

`scripts/eval/model_watch.py` is the first consumer. For a new model in a pinned
family it fetches the baseline named in `evals/model-watch/registry.json` and
adds a "Recorded behavior" line to the report. Its corpus scores stay in their
own result files, because they grade answers and not behavior.

A new model has no profile on its first pass, so its first line says "not
graded". A build adds a profile of each Claude model with 60 sessions, before it
has a route. Then run `scripts/eval/model_watch.py check --model <id>` to grade it.

`python -m scripts.cradle fidelity` is the second consumer. It grades the records of
worker copies ([Cradle](../cradle/README.md)) against the baseline of their model pick.

## Grade a later version

```bash
uv run python -m scripts.forge check --kind model --name claude-opus-5-5 --effort high \
  --at 2026-12-12 --candidate 2026-12-12_2026-12-26
```

Exit code 0 means the candidate stays inside every limit. Exit code 1 means it
does not, or that one side is not gradeable. The output says which. The candidate
window must not start before the baseline window ends, because sessions in both
windows would hide a change.

A pass does not identify a subject. The limits find drift between two versions
of one subject. Two different subjects can stay inside the same limits, and one
session can count for a model, a skill, and an agent.

A comparison of two models has a confounder: they did not do the same tasks. A
difference is a lead to follow, not proof that the model caused it.

| Check | Limit |
|---|---|
| Sessions | At least 30 on each side |
| Completeness (transcripts: records with model, effort, and usage; hub: successful requests that reported output) | At least 0.95 on each side |
| Tool error rate, request error rate | Differ by at most 0.05 |
| Median output tokens per request | Ratio from 0.67 to 1.5 |
| Tool mix (total variation distance) | At most 0.25 |

A metric that one side did not measure is `unavailable` and never a pass. The
limits are in `scripts/forge/schema.py`. They are provisional: a judgment, with no
calibration behind them. A changed limit does not change the stored profiles, but
`gradeable` in each file states the result under the limits of its build.

A transcript record without an effort level belongs to no model pick, so the
completeness of a pick cannot show it. The build prints how many it found.

## When a baseline is gradeable

The build splits the sessions of the window into an earlier and a later half (the
later one gets the odd session) and applies the same limits between them. A subject that does not
match itself cannot grade anything else. The profile is still stored, with the
failed checks in `stability`.

A gradeable baseline needs 60 sessions. On 2026-12-26 the busiest skill had 56
in one week, so the windows here are 14 days. Most subjects are still too thin
or too unstable: on 2026-12-26, 12 of the 55 stored versions are gradeable. `list` prints each one.

## Build a new version

The window must be closed, and it must end later than every stored version of the same subject.

1. Print the hub query: `uv run python -m scripts.forge hub-call --start D --end D`.
2. Run it through the gateway tool `hub-logs_run_query`. Save
   `{"params": <the printed params>, "result": <the answer>}` to a scratch file.
3. Build on the host that holds the transcripts, with `CLAUDE_CONFIG_DIR` set:
   `uv run python -m scripts.forge build --start D --end D --hub-results FILE`.
4. Commit the new files. If the build stopped partway, run it again first: it skips
   the versions that it already wrote.

The build covers each pick in `router/router.yaml`, each other Claude model with
60 sessions, and the ten skills and ten agents of this repository with the most
sessions. It leaves out eval sessions and the copied history of resumed sessions.
It names each router pick that has no session. It reads the stores and changes
nothing in them.

## Versions do not change

- A version is named by its window. The build refuses to rewrite one.
- A new version cannot end on or before the latest stored one, so the answer for
  a date up to the newest stored end stays the same. The build checks this in its
  own checkout only. A merge of two branches that each add a version can break it,
  so build on an up-to-date `main` and pin the digest.
- Each file carries a SHA-256 of its content, so an accidental edit does not
  load. An edit that also changes the hash loads. It fails a test only for a
  version whose digest a test pins, so pin the baseline that you use.

## Sources

| Store | Use |
|---|---|
| Session transcripts | Graded source for Claude picks, skills, and agents |
| Hub request log | Graded source for the picks of other providers. Context for Claude picks in the router |
| Hindsight | Not used. Its session documents are uploads of the same transcripts |

A model pick keeps one graded source in every version, or two versions could not
be compared. The hub counts every client of a pick in all projects. The
transcripts count this repository only. The hub query covers the router picks, so
a Claude model without a route has the hub status `not_queried`. The hub has no
tool data, so the tool checks of another provider's pick are `unavailable`.

Profiles are public. A tool keeps its name only when Claude Code ships it or
this repository already names its MCP server. A model keeps its name only when it
is a Claude or GPT id that this repository can already name. Every other name is
counted as `other`, or as `mcp__other` for an MCP server. The lists are in
`scripts/forge/labels.py`. Error text is reduced to a closed list of
failure modes.

A hub profile links to its raw rows by `query`: the view, the pick, and the
window. It holds no session list, because one pick can have over 10,000 sessions.

Session ids of transcripts are published as shortened SHA-256 values. The ids are
random, so a hash does not reveal one. A reader who already has an id, for example
from a public fixture of this repository, can match it. This command resolves the hashes to files on the build host:

```bash
uv run python -m scripts.forge sources --kind skill --name review --at 2026-12-26
```

## What the stores cannot answer

Every profile lists these under `unavailable`, with the reason:

- **Cost in dollars.** No store records a charge. Token counts are the cost measure.
- **Verified merge rate.** No store binds a session to a merged head. The nearest
  recorded outcome is `pr_session_rate`, the share of sessions that linked a pull
  request.

Both gaps are described in [router/GAPS.md](../router/GAPS.md).
