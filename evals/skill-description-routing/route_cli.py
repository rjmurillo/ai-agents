"""Organic skill routing through the real Claude Code CLI, one arm per catalog.

Each run starts `claude --print` in a fresh sandbox that holds every skill as a
stub: the real frontmatter of one arm, and a one-line body. `Skill` is the only
tool. The record keeps the first skill the model invoked, if any.

Usage (from a checkout that holds scripts/eval):
  uv run python route_cli.py --arms arms.json --queries queries.json \
      --out results.jsonl --models claude-sonnet-5-5 [--workers 2] [--limit N]

Resumable: a (model, arm, query id) already in --out is skipped unless it errored.

Each row records `served`, the models the API responses named, and `session`,
the CLI session id. A run that another model served, or that named no model,
is an error row, so it reruns and never reaches the score.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path.cwd() / "scripts" / "eval"))

import _transport_record as transports
from _claude_cli import PROVIDER_LABEL, _ClaudeCLIProvider
from _claude_skill_harness import PROVIDER, ambient_instruction_paths
from _cli_transport import run_cli

STUB_BODY = "\nRouting stub. Reply with the single word OK and stop.\n"
SYNTHETIC_MODEL = "<synthetic>"
_LOCK = threading.Lock()


def argv(model: str) -> list[str]:
    return [
        "claude",
        "--print",
        "--output-format",
        "stream-json",
        "--verbose",
        "--model",
        model,
        "--setting-sources",
        "project",
        "--strict-mcp-config",
        "--mcp-config",
        '{"mcpServers":{}}',
        "--tools",
        "Skill",
        "--no-session-persistence",
    ]


def installer(catalog: dict[str, dict[str, str]]) -> Callable[[Path], None]:
    def _install(workspace: Path) -> None:
        for name, entry in catalog.items():
            target = workspace / ".claude" / "skills" / name
            target.mkdir(parents=True)
            (target / "SKILL.md").write_text(
                f"---\n{entry['frontmatter']}\n---\n{STUB_BODY}", encoding="utf-8"
            )

    return _install


USAGE_KEYS = (
    "input_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
    "output_tokens",
)


def stream_events(stdout: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def skill_calls(event: dict[str, Any]) -> list[str]:
    """Return the skill named by each Skill tool call in one assistant event."""
    names = []
    for block in (event.get("message") or {}).get("content") or []:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "tool_use" and block.get("name") == "Skill":
            args = block.get("input") or {}
            names.append(str(args.get("skill") or args.get("command") or ""))
    return names


def result_usage(event: dict[str, Any]) -> dict[str, int]:
    raw = event.get("usage") or {}
    usage = {key: raw[key] for key in USAGE_KEYS if isinstance(raw.get(key), int)}
    if isinstance(event.get("num_turns"), int):
        usage["num_turns"] = event["num_turns"]
    return usage


def served_model(event: dict[str, Any]) -> str | None:
    """Return the model one assistant event's API response named.

    Claude Code labels a message it wrote itself, such as an API error, with
    SYNTHETIC_MODEL. No model served that message, so it names none.
    """
    model = (event.get("message") or {}).get("model")
    return model if isinstance(model, str) and model and model != SYNTHETIC_MODEL else None


def read_stream(stdout: str) -> dict[str, Any]:
    picked: list[str] = []
    served: list[str] = []
    listed = None
    session = None
    usage: dict[str, int] = {}
    completed = False
    error = None
    for event in stream_events(stdout):
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            skills = event.get("skills")
            listed = len(skills) if isinstance(skills, list) else None
            session = event.get("session_id") if isinstance(event.get("session_id"), str) else None
        elif kind == "assistant":
            picked.extend(skill_calls(event))
            model = served_model(event)
            if model and model not in served:
                served.append(model)
        elif kind == "result":
            failed = bool(event.get("is_error", False))
            completed = not failed
            error = str(event.get("subtype") or "error")[:80] if failed else error
            usage.update(result_usage(event))
    return {
        "picked": picked,
        "served": served,
        "session": session,
        "listed": listed,
        "usage": usage,
        "completed": completed,
        "error": error,
    }


def judge(model: str, target: str, facts: dict[str, Any]) -> dict[str, object]:
    """Score one run. A run the requested model did not serve alone is an error."""
    first = facts["picked"][0].lstrip("/") if facts["picked"] else None
    verdict: dict[str, object] = {"first": first}
    if facts["served"] != [model]:
        why = f"served by {facts['served'] or 'no named model'}, not {model}"
        verdict["outcome"] = "error"
        verdict["error"] = "; ".join(filter(None, (why, facts["error"])))[:160]
    elif first is None:
        verdict["outcome"] = "none" if facts["completed"] else "error"
    else:
        verdict["outcome"] = "correct" if first == target else "wrong"
    return verdict


def cli_env(profile: Path, timeout: float, char_budget: int | None) -> dict[str, str]:
    """Build the Claude CLI environment for one run in an isolated profile.

    Args:
        profile: The temporary profile directory the CLI treats as its home.
        timeout: The provider timeout in seconds.
        char_budget: The skill listing character cap, or None for the host default.

    Returns:
        The environment mapping to pass to the CLI.
    """
    provider = _ClaudeCLIProvider(executable="claude", timeout=timeout)
    credential = provider._resolve_credential("claude")
    env: dict[str, str] = provider._build_env(profile, credential, inherit=False)
    if char_budget:
        env["SLASH_COMMAND_TOOL_CHAR_BUDGET"] = str(char_budget)
    return env


def run_turn(
    cli_argv: list[str],
    prompt: str,
    env: dict[str, str],
    timeout: float,
    catalog: dict[str, dict[str, str]],
) -> str:
    """Run one CLI turn with the catalog installed as skills and return its stdout.

    Args:
        cli_argv: The CLI argument vector.
        prompt: The text sent on stdin.
        env: The environment from `cli_env`.
        timeout: The run timeout in seconds.
        catalog: The skills to install in the run directory before the CLI starts.

    Returns:
        The stream-json stdout of the run.
    """
    done = run_cli(
        cli_argv,
        prompt,
        provider_label=PROVIDER_LABEL,
        env=env,
        timeout=timeout,
        prepare=installer(catalog),
    )
    stdout: str = done.stdout
    return stdout


def run_one(
    model: str,
    arm: str,
    query: dict[str, str],
    catalog: dict[str, dict[str, str]],
    out: Path,
    timeout: float,
    char_budget: int | None = None,
) -> None:
    record: dict[str, object] = {
        "model": model,
        "arm": arm,
        "id": query["id"],
        "skill": query["skill"],
        "kind": query["kind"],
        "char_budget": char_budget,
        "served": [],
        "session": None,
    }
    started = time.time()
    try:
        with tempfile.TemporaryDirectory(prefix="eval-route-") as profile:
            env = cli_env(Path(profile), timeout, char_budget)
            stdout = run_turn(argv(model), query["query"], env, timeout, catalog)
        facts = read_stream(stdout)
        record.update(facts)
        record.update(judge(model, query["skill"], facts))
    except Exception as exc:
        record["outcome"] = "error"
        record["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
    if record["outcome"] == "error":
        why = record["error"] or "the run did not complete"
        print(f"{query['id']} failed: {why}", file=sys.stderr, flush=True)
    record["seconds"] = round(time.time() - started, 1)
    record["transport"] = transports.transport_record(provider=PROVIDER)
    with _LOCK, out.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--arms", required=True)
    parser.add_argument("--queries", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument(
        "--models",
        nargs="+",
        required=True,
        help="full model ids, as the API names them; an alias makes every run an error",
    )
    parser.add_argument("--arm-names", nargs="+", default=["before", "after"])
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--timeout", type=float, default=240.0)
    parser.add_argument(
        "--char-budget",
        type=int,
        help="SLASH_COMMAND_TOOL_CHAR_BUDGET for the child; lifts the listing cap",
    )
    args = parser.parse_args()
    if args.workers > 2:
        parser.error("at most 2 workers: the hub cap for eval streams")
    return args


def finished_runs(out: Path) -> set[tuple[str, str, str]]:
    """Return the (model, arm, query id) of every checked row that did not error.

    A row with no `served` field predates the serving-model check. It reruns,
    so a resumed result file holds no unchecked row.
    """
    if not out.exists():
        return set()
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    return {
        (row["model"], row["arm"], row["id"])
        for row in rows
        if row.get("outcome") != "error" and "served" in row
    }


def main() -> int:
    args = parse_args()
    ambient = ambient_instruction_paths(Path(tempfile.gettempdir()))
    if ambient:
        print(f"sandbox sits under instruction files: {ambient}", file=sys.stderr)
        return 2
    arms = json.load(open(args.arms, encoding="utf-8"))
    queries = json.load(open(args.queries, encoding="utf-8"))
    if args.limit:
        queries = queries[: args.limit]
    out = Path(args.out)
    seen = finished_runs(out)
    jobs = [
        (model, arm, query)
        for model in args.models
        for query in queries
        for arm in args.arm_names
        if (model, arm, query["id"]) not in seen
    ]
    print(f"jobs {len(jobs)} (skipped {len(seen)})", flush=True)
    started = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for model, arm, query in jobs:
            pool.submit(run_one, model, arm, query, arms[arm], out, args.timeout, args.char_budget)
    transports.reported_transport(provider=PROVIDER, calls=len(jobs))
    print(f"done in {round(time.time() - started)} wall seconds", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
