# receipts

Checks the claims in the agent's last reply against the tool results of the same session. Each claim gets one stamp: `proven`, `contradicted`, or `no receipt`.

## When to use it

- The agent says that tests pass, a commit is pushed, or a pull request is merged, and you want the proof.
- You want to know which claims in a long reply no command ever showed.
- You ask `did you really run the tests` or `did you fix it, or just say so`.

## When not to use it

- You want to know whether the code is correct. Run the tests, or use [`review`](review.md).
- You want to check a claim about another product or a vendor. Use [`ai-agents-external-claims`](ai-agents-external-claims.md).
- You want proof that a CI check ran, or that evidence is independent: use [`evidence-provenance`](evidence-provenance.md).

## Quick start

In Claude Code, after a reply, in a checkout of this repository:

```text
/receipts
```

With the installed plugin:

```text
/project-toolkit:receipts
```

## What you get

One line for each claim, in reading order:

```text
Turn 3 of 3: 3 claims checked.
- proven: tests, "36 tests pass", call 12 (Bash): this run printed the passing result
- contradicted: pushed, "I pushed", call 14 (Bash): the remote refused the last push
- no receipt: build, "The build passes", no call: no build ran in this turn
```

| Verdict | Meaning |
| --- | --- |
| `proven` | The output of the cited call shows the claim. |
| `contradicted` | The output of a call in the same turn shows the opposite. |
| `no receipt` | No call settles the claim. The claim can still be true. |

The check covers 12 kinds of claim: `tests`, `ci`, `build`, `sha`, `committed`, `pushed`, `merged`, `pr_opened`, `deployed`, `url`, `file`, and `number`.

**Measured.** In the [release gate](../../evals/receipts/README.md) of 2027-01-01, 192 of 200 `proven` stamps were correct, by agent labels (Claude Haiku 5.5). Read a stamp as a pointer to a call, and look at the call.

**Unmeasured kinds.** `ci`, `build`, `pushed`, `deployed`, and `url` had fewer than 10 judged stamps on 2027-01-01.

**Silence is not proof.** The gate also drew 100 Claude Code replies that had a completion word and a tool call, but no `proven` or `contradicted` stamp. An agent labeled 60 of them: 20 had a claim without support, and the sheet did not settle 12 (2027-01-01). That is over the limit of 21 in 100, so the gate for missed claims is not met.

## Advanced use

The script takes two flags:

| Flag | Use |
| --- | --- |
| `--turn N` | Judge turn N, counted from 1. |
| `--transcript PATH` | Read another session: a Claude Code JSONL file or a Copilot CLI `events.jsonl` file. |

What the check does not do:

- It does not read the work of a subagent. A claim that rests on a subagent's report gets `no receipt`.
- It does not judge what a commit does. `a1b2c3d fixes the leak` gets `no receipt`, because a log line shows only that the commit exists.
- It does not find every claim. An unusual wording gets no line at all.

This repository also holds a Claude Code Stop hook that shows `proven` and `contradicted` stamps after a reply. It is not registered yet, so it does not run, and no plugin ships it. When it is registered, `AI_AGENTS_RECEIPTS=0` or `AI_AGENTS_RECEIPTS=off` turns it off. It never blocks a stop.

Privacy: the script reads one local file and prints to your terminal. It writes no transcript text.
Python can keep its usual `__pycache__` files beside the library.

The idea comes from an open-source claim checker that [REQ-050](../../.project-toolkit/specs/requirements/REQ-050-receipts-stop-annotation.md) describes. The code here is this repository's own.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes, with `--transcript` |
| Codex | Installed, but it cannot read Codex sessions |
| Cursor | Installed, but it cannot read Cursor sessions |
| Muse | Installed, but it cannot read Muse sessions |

## Related

- [`evidence-provenance`](evidence-provenance.md): checks whether evidence is independent and whether a check really ran.
- [`stuck-detection`](stuck-detection.md): finds agent loops.
- Source: [`SKILL.md`](../../src/claude/skills/receipts/SKILL.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
