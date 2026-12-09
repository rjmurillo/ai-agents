# retrospective

Turns a session or task into written learnings. It gathers evidence, runs Five Whys and fishbone diagnosis, scores each learning for atomicity, and writes a retrospective file. It also has two light modes: reflect mode captures one lesson, and checkpoint mode saves a recovery point.

## When to use it

- A reflect pass (`/retrospective reflect`) produced a high-confidence finding.
- `main` went red, or a merge was reverted or force-fixed.
- You corrected the work explicitly and want root-cause analysis.
- An unfilled auto-retro skeleton exists in `.project-toolkit/retrospective/`.
- Trigger phrases: `run a retrospective`, `retro fill`, `list pending retros`, `extract learnings from this session`, `diagnose this failure`, `what did we learn`.
- You corrected or praised the agent ("no", "wrong", "perfect") and want to capture one lesson: use reflect mode.
- You want a mid-session save point: say `checkpoint this` or `save a recovery point`, or use checkpoint mode. It runs only when you ask.

## When not to use it

- You want root-cause analysis on a single correction: reflect mode captures the lesson only. Run a full retrospective instead.
- You want a retrospective from a checkpoint: checkpoint mode is a save point, not an analysis.
- A session ended and nothing above fired. A calendar is not a trigger.

## Quick start

In Claude Code, after a plugin install, run:

```text
/project-toolkit:retrospective the CI outage on 2026-11-09
```

In a Claude Code session inside a checkout of this repository, drop the prefix: `/retrospective the CI outage on 2026-11-09`. In GitHub Copilot CLI, name the skill with a slash in your prompt, such as `Use the /retrospective skill to ...`.

The argument is the scope. A bare `/retrospective` asks you for one. Use `list` to see pending skeletons, or `fill <YYYY-MM-DD>` to fill one.

Two modes skip the full analysis:

```text
/retrospective reflect
/retrospective checkpoint before-refactor
```

Reflect mode rates each lesson HIGH, MED, or LOW and saves only what you approve. Checkpoint mode (`checkpoint [label]`) writes a timestamped, secret-redacted snapshot. It does not commit or push.

## What you get

One Markdown file at `.project-toolkit/retrospective/YYYY-MM-DD-[scope].md`, matching the Learning Extraction Template. Each learning carries an atomicity score and an evidence reference. Learnings scoring at least 70 percent are persisted to Serena memory. If the memory write fails, the artifact notes it.

When you fill an auto-retro skeleton, the skill overwrites the placeholders in the existing `YYYY-MM-DD-auto-retro.md` and removes the UNFILLED banner. Nothing writes new skeletons, because the Stop hook that did was deleted. Existing ones are historical but still fillable.

Reflect mode gives confidence-rated lessons (HIGH, MED, LOW) after a correction, praise, or edge case. Approved lessons go to project memory. Nothing is saved before you approve.

Checkpoint mode writes one snapshot file under the resolved checkpoints directory (`checkpoints/` beside the retrospective artifacts) and links it from the active session log. It redacts secrets.

The skill reads evidence and writes one artifact plus memory entries. It does not open PRs or file issues. Actionable items go in the artifact's `Findings for the owner` table, and the owner decides what becomes tracked work.

## Advanced use

The skill runs six phases in order:

| Phase | Purpose | Tools |
| --- | --- | --- |
| 0. Data gathering | Facts before interpretation. | `friction_report.py candidates` first (it lists failed calls that a later call got past, from the newest transcript; pass `--transcript PATH` for an earlier Claude Code session; gather other hosts by hand), then 4-Step Debrief, Execution Trace, Outcome Classification (Mad, Sad, Glad). |
| 1. Generate insights | Find causes. | Five Whys (mandatory for every failure), Fishbone, Force Field, Patterns and Shifts, Learning Matrix. |
| 2. Diagnosis | Prioritize findings. | Root-cause pattern storage. `diagnose this failure` stops here. |
| 3. Decide | Move to action. | Action Classification (Keep, Drop, Add, Modify), SMART validation, dependency ordering. |
| 4. Learning extraction | Score and assemble. | Atomicity score 0 to 100 percent. Vague statements are rejected. |
| 5. Persist and close | Store and evaluate. | Memory write, +/Delta, ROTI, Helped, Hindered, Hypothesis. |

Evidence sources are the latest session log under `.project-toolkit/sessions/`, `git log` for the period, optional GitHub activity through the `github` skill, and an optional native Copilot journal. A missing source is marked absent. The skill never invents data.

Run the scripts from the root of a checkout of this repository:

```bash
uv run python .claude/skills/retrospective/scripts/run_retrospective.py --scope 2026-11-09 --since "1 day ago" --learning "Pin actions to a SHA"
uv run python .claude/skills/retrospective/scripts/extract_evidence.py --scope 2026-11-09 --journal "$HOME/.copilot/session-state/$SESSION_ID/events.jsonl"
uv run python .claude/skills/retrospective/scripts/score_atomicity.py "Run pre_pr.py before every push" --json
```

| Script | Flags | Exit codes |
| --- | --- | --- |
| `run_retrospective.py` | `--scope`, `--project-dir`, `--since`, `--learning` (repeatable), `--fill`, `--output` | 0 artifact written, 1 a learning scored below threshold (artifact still written), 2 usage or configuration error, 3 external failure |
| `extract_evidence.py` | `--scope`, `--project-dir`, `--since`, `--journal` | 0 evidence gathered, 2 bad project directory, 3 external failure |
| `score_atomicity.py` | `learning` (or stdin), `--json` | 0 at or above 70 percent, 1 below, 2 no learning given |

The `fill` and `list` argument handling is in [`references/skeleton-fill.md`](../../src/claude/skills/retrospective/references/skeleton-fill.md). The rubrics live in [`frameworks.md`](../../src/claude/skills/retrospective/references/frameworks.md) and [`diagnosis-and-actions.md`](../../src/claude/skills/retrospective/references/diagnosis-and-actions.md). The [`retrospective` agent](../agents/retrospective.md) loads these references.

For a large session log, distill it once with the context optimizer in the [`research`](research.md) skill and search the raw source for any detail the digest lacks.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

## Related

- [`retrospective` agent](../agents/retrospective.md): the agent that loads this skill's rubrics.
- Reflect mode procedure: [`reflect.md`](../../src/claude/skills/retrospective/references/reflect.md).
- Checkpoint mode procedure: [`checkpoint.md`](../../src/claude/skills/retrospective/references/checkpoint.md).
- Source: [`SKILL.md`](../../src/claude/skills/retrospective/SKILL.md)
- Reference: [`learning-template.md`](../../src/claude/skills/retrospective/references/learning-template.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
