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

In a test, call `Forge(DEFAULT_STORE).baseline(subject, at)` and pin the digest.
`tests/forge/test_forge_fidelity.py` is the working example.

`scripts/eval/model_watch.py` is the first consumer. For a new model in a pinned
family it fetches the baseline named in `evals/model-watch/registry.json` and
adds a "Recorded behavior" line to the report. Its corpus scores stay in their
own result files, because they grade answers and not behavior.

## Grade a later version

```bash
uv run python -m scripts.forge check --kind model --name claude-opus-5-5 --effort high \
  --at 2026-12-12 --candidate 2026-12-12_2026-12-26
```

Exit code 0 means the candidate behaves like the baseline.

| Check | Limit |
|---|---|
| Sessions | At least 30 on each side |
| Completeness (records with model, effort, and usage) | At least 0.95 on each side |
| Tool error rate, request error rate | Differ by at most 0.05 |
| Median output tokens per request | Ratio from 0.67 to 1.5 |
| Tool mix (total variation distance) | At most 0.25 |

A metric that one side did not measure is `unavailable` and never a pass. The
limits were set before the first measurement. They are in
`scripts/forge/schema.py`.

## When a baseline is gradeable

The build splits the sessions of the window into an earlier and a later half of
equal size and applies the same limits between them. A subject that does not
match itself cannot grade anything else. The profile is still stored, with the
failed checks in `stability`.

A gradeable baseline needs 60 sessions. On 2026-12-26 the busiest skill had 56
in one week, so the windows here are 14 days.

## Build a new version

The window must be closed, and it must end later than every stored version.

1. Print the hub query: `uv run python -m scripts.forge hub-call --start D --end D`.
2. Run it through the gateway tool `hub-logs_run_query`. Save
   `{"params": <the printed params>, "result": <the answer>}` to a scratch file.
3. Build on the host that holds the transcripts, with `CLAUDE_CONFIG_DIR` set:
   `uv run python -m scripts.forge build --start D --end D --hub-results FILE`.
4. Commit the new files.

The build covers each pick in `router/router.yaml` and the ten skills and ten
agents of this repository with the most sessions. It leaves out eval sessions
and the copied history of resumed sessions. It reads the stores and changes
nothing in them.

## Versions do not change

- A version is named by its window. The build refuses to rewrite one.
- A new version cannot end on or before the latest stored one, so the answer for
  a past date stays the same.
- Each file carries a SHA-256 of its content. A changed file does not load.

## Sources

| Store | Use |
|---|---|
| Session transcripts | Graded source for Claude picks, skills, and agents |
| Hub request log | Graded source for the picks of other providers. Context for Claude picks |
| Hindsight | Not used. Its session documents are uploads of the same transcripts |

A model pick keeps one graded source in every version, or two versions could not
be compared. The hub counts every client of a pick in all projects. The
transcripts count this repository only.

Profiles are public. A tool keeps its name only when Claude Code ships it or
this repository already names its MCP server. A model keeps its name only when it
is a published Claude or GPT id. Every other name is counted as `other`. The lists
are in `scripts/forge/transcripts.py`. Error text is reduced to a closed list of
failure modes.

A hub profile links to its raw rows by `query`: the view, the pick, and the
window. It holds no session list, because one pick can have over 10,000 sessions.

Session ids of transcripts are published as shortened SHA-256 values. This command resolves
them to files on the build host:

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
