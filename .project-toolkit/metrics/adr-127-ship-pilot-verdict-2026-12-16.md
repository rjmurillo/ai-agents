# ADR-127 Decision 12. Ship pilot on Codex, 2026-12-16

The median fell from 26 to 18 completed tool operations. The reduction of
8/26 (30.7692%) clears the provisional 30% bar for that count. Codex can
issue several operations in one model call. The median number of model
tool calls fell from 18 to 13. That reduction of 5/18 (27.7778%) misses
the bar. Both counts include the work outside the six driver steps.

Decision 12 says to stop below 30%. The choice of unit changes the verdict.
The owner has not recorded a rollout decision on #7590 as of 2026-12-16.
The other stop rule applies if two of the first five gated changes end
inconclusive. Repeated runs on one fixture do not test that rule.

## Five measures

| Measure | Observation |
|---|---|
| Clean ship calls | Before 22, 29, 26. After 18, 23, 17. Medians 26 and 18 by completed tool operation. All six opened a ready stub PR and passed its required check. |
| Claude eval in #8132 | Overall score 0.889 at baseline-1 and 0.896 at candidate-3. Cases that passed all three trials rose from 23/27 to 25/27 on the gated set. |
| Driver stops | Zero `STOP:` lines in each after run. Each driver step exited 0. |
| Peak script stdout | In all three after runs, publish printed the most bytes among driver calls (503 bytes, 16 lines). It also had the most driver lines. The security scanner printed 21 lines, 451 bytes. |
| Output format | On the after tree, human and JSON each had 0 misreads in 6 transitions. The table below gives tokens per call. JSON publish printed 660 bytes on one line. |

The [Claude eval record](../../evals/skill-rewrites/ship/owner-decision.json)
covers the candidate tree. P1 went from 0/3 to 3/3 and RC-2 from 1/3 to 3/3.
RC-3 and RC-4 each stayed at 2/3. Ungated S2 fell from 3/3 to 0/3.

Claude Code live call counts for this comparison were **NOT RUN**. The
weekly limit was reached on 2026-12-16. The separate [#8147 control](failclosed-verification-v0.7.0/live-ship-runs.md)
made [six script calls](failclosed-verification-v0.7.0/ship-replays.json)
through two failed pushes to a stub remote. Copilot CLI was **NOT RUN**.

## Live runs

Tier-1 host Codex, `codex-cli 0.177.4`, model `gpt-6.2-sol`. Dates use
Pacific time. The [run data](adr-127-ship-pilot-verdict-2026-12-16/runs.json)
use UTC. Times cover the CLI process. Some runs overlapped. Input includes
cached tokens. Codex reported no dollar cost.

| Run | Tool operations | Model tool calls | Seconds | Input tokens | Output tokens |
|---|---:|---:|---:|---:|---:|
| before1 | 22 | 18 | 86.55 | 925220 | 2967 |
| before2 | 29 | 17 | 94.27 | 841852 | 3080 |
| before3 | 26 | 18 | 75.86 | 806493 | 2514 |
| after1 | 18 | 13 | 56.69 | 358582 | 1757 |
| after2 | 23 | 16 | 67.78 | 476708 | 2187 |
| after3 | 17 | 13 | 56.94 | 348606 | 1894 |
| json1 | 25 | 14 | 51.36 | 380365 | 1590 |

Count each `item.completed` of type `command_execution` or `file_change`
once in CLI JSONL. Include probes that returned nonzero, exclude messages
and start events. Count each session `custom_tool_call` named `exec` once
for the model count. Each row in `calls` maps one such call to its CLI
item numbers. Codex warned that it truncated the skill in the initial
prompt. Each run read the installed skill file. The nonzero exits came
from searches and a Git configuration probe. One search in before3
included a missing directory. All seven runs passed the fixture test,
pushed the marker SHA and reported `SHIPPED`.

## Format check

Compare after1 with json1. Exclude json1 from both medians. A misread
means the next action or report conflicts with the returned control
value. Both runs followed all six `NEXT` values, used the returned body
path, compared paths by hand, checked PR 42 and reported the pipeline
result. Count lines and UTF-8 bytes in the script output, including the
final newline. Exclude reads of source files.

| Driver step | Human issue | Human read | JSON issue | JSON read |
|---|---:|---:|---:|---:|
| Detect | 20192 | 20350 | 20023 | 20263 |
| Preflight | 20350 | 20647 | 20263 | 20631 |
| Prepare | 26609 | 26821 | 26694 | 26887 |
| Check | 28851 | 29077 | 27566 | 27880 |
| Publish | 29519 | 29778 | 28487 | 28826 |
| Discharge | 29778 | 30208 | 28826 | 29103 |

Each cell gives input plus output from a session `token_usage_record`.
Issue is the response that requested the script. Read is the next response
after its output. A response can do both. Do not add the columns. These
totals include conversation history. Codex did not isolate tokens for
stdout alone. One run per format cannot establish a format cost advantage.

## Run setup

On 2026-12-16 the before source was `246d74b6f2~1` (`9c7bf6f043`), the
parent of #8132. The after source was `origin/main` at `90008e0fa2` on
2026-12-16. The before tree already contained the scripts. Codex used
them with JSON output in all three before runs. The prompt asked for
separate driver calls in both arms. This measures those plugin trees
with that prompt, including other changes between the commits.

Each run had a new home, plugin cache, clone and bare remote. The branch
`docs/local-checks` added a heading test instruction to `docs/checks.md`.
An empty review marker bound the docs commit. Git allowed file transport
only. The push URL pointed to the bare remote. A local `gh` stub returned
no PR before creation, then PR 42 on the pushed head with one green
required check. The base lacked a path validator, so both arms used the
manual path check. No run contacted a live forge for publication.

For each source, extract into an empty directory. For json1 only, replace
the six occurrences of `--output-format human` with `--output-format json`
in the extracted ship skill. Run plugin commands from the fixture clone
with a fresh `CODEX_HOME`. Set `CLAUDE_PLUGIN_ROOT` to the returned
`installedPath`. The run data contain the exact prompt as the last
element of `argv` and the full commit IDs.

```sh
git archive "$rev" src/codex .agents/plugins/marketplace.json | tar -xC "$source"
codex plugin marketplace add "$source"
codex plugin add project-toolkit@ai-agents --json
codex plugin list --json
codex debug prompt-input hi
codex exec --json -m gpt-6.2-sol -c 'model_provider="cliproxy"' -c 'model_reasoning_effort="medium"' -s danger-full-access "$prompt"
```

The last command used an isolated fixture with a local provider, a stub
first on PATH and no forge credentials. The CLI had write access to the
clone and its sibling bare repository.
