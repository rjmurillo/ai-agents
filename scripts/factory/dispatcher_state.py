"""Pin the config version of a dispatcher cycle, and check its state record.

Each command works on one file: June's state file, or the ledger comment body that the T3
runner holds in a temporary file. The text around the ``json`` block of a comment body stays
as it is. The runner still writes its own store. The contract is
``state-record.md`` in ``.project-toolkit/factory/dispatcher/``, with the "State contract"
section of ``README.md`` there. Every command prints JSON.

Usage:
    uv run python scripts/factory/dispatcher_state.py pin --state-file F --cycle ID
    uv run python scripts/factory/dispatcher_state.py check --state-file F
    uv run python scripts/factory/dispatcher_state.py upgrade --state-file F [--history-checked]

EXIT CODES (ADR-035):
    0 - ok
    1 - logic error (the record breaks its contract, or the change is not safe)
    2 - config error (unreadable state file, unknown commit, shallow clone)
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.ci.merge_tree_materialization import run_git
from scripts.eval.actionability_io import atomic_write_text
from scripts.factory.loop_core import (
    EXIT_CONFIG,
    EXIT_LOGIC,
    EXIT_OK,
    REPO_ROOT,
    Json,
    JsonObject,
    LoopError,
    load_json_strict,
    schema_errors,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    Handler = Callable[[argparse.Namespace], tuple[int, JsonObject]]

FACTORY = ".project-toolkit/factory"
SCHEMA_PATH = f"{FACTORY}/dispatcher/state.schema.json"
# The files that a cycle reads as its rules. A schema only checks the record.
CONFIG_PATHS = (
    f"{FACTORY}/director.md",
    f"{FACTORY}/grading.md",
    f"{FACTORY}/protocol.md",
    f"{FACTORY}/threads.md",
    f"{FACTORY}/dispatcher",
    f"{FACTORY}/router/router.yaml",
    f"{FACTORY}/router/QUOTA.md",
    f"{FACTORY}/router/ANALYSIS.md",
    f"{FACTORY}/router/WORKER-EFFORT-TEST.md",
    f"{FACTORY}/router/worker-effort-test.yaml",
    "scripts/factory/dispatch_guard.py",
    "scripts/factory/dispatch_kinds.py",
    "scripts/factory/dispatch_owed.py",
    "scripts/factory/dispatch_recheck.py",
    "scripts/factory/dispatch_rules.py",
    "scripts/factory/dispatch_state.py",
    "scripts/factory/effort_test.py",
    "scripts/factory/effort_test_arms.py",
    "scripts/factory/effort_test_config.py",
    "scripts/factory/effort_test_lanes.py",
    "scripts/factory/effort_test_report.py",
    "scripts/factory/model_frontier_pairs.py",
    "scripts/factory/model_frontier_report.py",
    "scripts/factory/model_frontier_rows.py",
    "scripts/factory/model_frontier_switch.py",
    "scripts/factory/router_capture.py",
)
NOT_CONFIG = f":(exclude,glob){FACTORY}/**/*.schema.json"
# An empty value here says "nothing happened", so a person looks for lost history first.
HISTORY_SECTIONS = ("pending_launch", "merge_train", "tier_b_incidents", "tier_a_promotions")
# Every record had these from the start, so a missing one is lost data.
LIVE_LISTS = ("active_workers", "finished")
MAX_CHANGES = 20
_FENCE = re.compile(r"^```json[ \t]*\r?\n(?P<body>.*?)^```", re.MULTILINE | re.DOTALL)
SCRIPT = "uv run python scripts/factory/dispatcher_state.py"


class StateFile(NamedTuple):
    """A state record and the path and layout it came from."""

    path: Path
    data: JsonObject
    multiline: bool
    before: str = ""
    after: str = "\n"


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_schema() -> JsonObject:
    text = (REPO_ROOT / SCHEMA_PATH).read_text(encoding="utf-8")
    return cast("JsonObject", json.loads(text))


def _split_fence(text: str) -> tuple[str, str, str]:
    """Split a ledger comment body around its one ``json`` block. Plain JSON has no block.

    Returns:
        The text before the JSON, the JSON, and the text after it.

    Raises:
        ValueError: When the text holds two or more blocks.
    """
    blocks = list(_FENCE.finditer(text))
    if not blocks:
        return "", text, "\n"
    if len(blocks) > 1:
        message = f"{len(blocks)} json blocks, and the state must be the only one"
        raise ValueError(message)
    start, end = blocks[0].span("body")
    return text[:start], text[start:end], "\n" + text[end:]


def load_state(path: Path) -> StateFile:
    """Read a state record.

    Returns:
        The record with its path and layout.

    Raises:
        LoopError: Exit 2 when the file is unreadable or holds no JSON object.
    """
    try:
        text = path.read_text(encoding="utf-8")
        before, body, after = _split_fence(text)
        data = load_json_strict(body)
    except (OSError, ValueError) as exc:
        message = f"cannot read the state file {path}. Pass the state JSON or the ledger body"
        raise LoopError(EXIT_CONFIG, message) from exc
    if not isinstance(data, dict):
        message = f"the state file {path} holds no JSON object. Pass the whole state record"
        raise LoopError(EXIT_CONFIG, message)
    return StateFile(path, data, "\n" in body.strip(), before, after)


def _compact(value: Json) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def save_state(state: StateFile) -> None:
    """Write the record with compact values, because a GitHub comment has a size limit.

    A record that had more than one line gets one line for each top-level field.
    """
    text = _compact(state.data)
    if state.multiline:
        rows = (f"  {_compact(name)}: {_compact(value)}" for name, value in state.data.items())
        text = "{\n" + ",\n".join(rows) + "\n}"
    atomic_write_text(state.path, state.before + text + state.after)


def _git(repo: Path, *args: str) -> str:
    result = run_git(repo, *args)
    if result.returncode != 0:
        detail = result.stderr.strip() or f"exit {result.returncode}"
        raise LoopError(EXIT_CONFIG, f"git {args[0]} failed in {repo}: {detail}")
    return result.stdout.strip()


def config_version(repo: Path, commit: str) -> tuple[str, str]:
    """Resolve ``commit`` and find the last change to the config on its first-parent line.

    Returns:
        The full commit SHA, and the full SHA of the commit that set the config version.

    Raises:
        LoopError: Exit 2 for a shallow clone, an unknown commit, or a commit with no config.
    """
    if _git(repo, "rev-parse", "--is-shallow-repository") == "true":
        message = "this clone is shallow, so the config version is unknown. Run: "
        raise LoopError(EXIT_CONFIG, f"{message}git fetch --unshallow origin")
    try:
        sha = _git(repo, "rev-parse", "--verify", "--end-of-options", f"{commit}^{{commit}}")
    except LoopError as exc:
        message = f"unknown commit {commit!r}. Run git fetch origin main, then pass origin/main"
        raise LoopError(EXIT_CONFIG, message) from exc
    paths = ("--", *CONFIG_PATHS, NOT_CONFIG)
    version = _git(repo, "log", "-1", "--first-parent", "--format=%H", sha, *paths)
    if not version:
        raise LoopError(EXIT_CONFIG, f"commit {sha} holds no dispatcher config")
    return sha, version


def issues_in_flight(state: JsonObject) -> list[int]:
    """List the issues with an active worker or a pending launch.

    Returns:
        The sorted issue numbers.

    Raises:
        LoopError: Exit 1 when the workers are not a list, or when a worker or the pending
            launch names no issue.
    """
    workers = state.get("active_workers")
    pending = state.get("pending_launch")
    rows = [*workers, *([pending] if pending else [])] if isinstance(workers, list) else [None]
    numbers = [row.get("issue") if isinstance(row, dict) else None for row in rows]
    # A bool is also an int in Python, and it is not an issue number.
    if not {type(number) for number in numbers} <= {int}:
        message = "an active worker or the pending launch names no issue number. Run: "
        raise LoopError(EXIT_LOGIC, f"{message}{SCRIPT} check --state-file <file>")
    return sorted(set(cast("list[int]", numbers)))


def pin(
    state: JsonObject, cycle: str, resolve: Callable[[], tuple[str, str]], now: str
) -> JsonObject:
    """Pin the config for ``cycle`` in ``state``, and record a version change.

    A cycle that already has a pin keeps it, so a resumed cycle ends under the version it
    started with, and does not call ``resolve``.

    Returns:
        The pin, and whether this call resumed a cycle or changed the version.

    Raises:
        LoopError: Exit 1 when the saved pin or change list has the wrong type.
    """
    saved = state.get("config")
    rule = cast("JsonObject", load_schema()["properties"])["config"]
    if schema_errors(cast("JsonObject", rule), saved) or not isinstance(saved, dict | None):
        message = "the saved `config` breaks its contract. Run the check command"
        raise LoopError(EXIT_LOGIC, message)
    if saved and saved.get("cycle") == cycle:
        return {**saved, "resumed": True, "changed": False}
    changes = state.setdefault("config_changes", [])
    if not isinstance(changes, list):
        message = "`config_changes` is not a list. Run the check command"
        raise LoopError(EXIT_LOGIC, message)
    commit, version = resolve()
    previous = saved.get("version") if saved else None
    changed = previous is not None and previous != version
    if changed:
        issues = cast("list[Json]", issues_in_flight(state))
        row: JsonObject = {"cycle": cycle, "at": now, "from": previous}
        changes.append({**row, "to": version, "issues": issues})
        del changes[:-MAX_CHANGES]
    config: JsonObject = {"cycle": cycle, "commit": commit, "version": version, "pinned_at": now}
    state["config"] = config
    return {**config, "resumed": False, "changed": changed}


RESTORE = "Restore it from the last good record. An empty list hides lost data."


def missing_sections(state: JsonObject, schema: JsonObject) -> list[str]:
    return [name for name in cast("list[str]", schema["required"]) if name not in state]


def check(state: JsonObject) -> tuple[list[JsonObject], list[JsonObject]]:
    """Compare a state record with its contract.

    Returns:
        The problems, and the warnings. Each row names the path, what is wrong, and the fix.
    """
    schema = load_schema()
    fields = cast("JsonObject", schema["properties"])
    problems: list[JsonObject] = []
    for name in missing_sections(state, schema):
        fix = f"{SCRIPT} upgrade --state-file <file>"
        if "default" not in cast("JsonObject", fields[name]):
            fix = "Set it by hand, as state-record.md shows."
        if name in LIVE_LISTS:
            fix = RESTORE
        problems.append({"path": name, "problem": "the section is missing", "fix": fix})
    for line in schema_errors({**schema, "required": []}, state):
        path, _, problem = line.partition(": ")
        fix = "Correct the value, as state-record.md shows."
        if path in LIVE_LISTS:
            fix = RESTORE
        problems.append({"path": path, "problem": problem, "fix": fix})
    warnings: list[JsonObject] = [
        {
            "path": name,
            "problem": "the contract does not define this field, so no rule keeps it current",
            "fix": "Move cycle history to `dispatch_cycles`, or remove the field.",
        }
        for name in state
        if name not in fields
    ]
    workers = state.get("active_workers")
    for index, worker in enumerate(workers if isinstance(workers, list) else []):
        if isinstance(worker, dict) and not worker.get("config_version"):
            problem = f"the worker for issue {worker.get('issue')} names no config version"
            fix = "None for a worker from before the pin. A new launch records it."
            path = f"active_workers.{index}.config_version"
            warnings.append({"path": path, "problem": problem, "fix": fix})
    return problems, warnings


def upgrade(state: JsonObject, *, history_checked: bool) -> tuple[list[str], list[str]]:
    """Add each missing section with its empty value.

    Returns:
        The added sections, and the missing ones that only a person can fill.

    Raises:
        LoopError: Exit 1 when the record has another schema, or when an empty section
            could hide real history.
    """
    schema = load_schema()
    fields = cast("dict[str, JsonObject]", schema["properties"])
    known = fields["schema"]["const"]
    if state.get("schema", known) != known:
        message = f"the record says schema {state['schema']!r}, and this command knows {known!r}. "
        raise LoopError(EXIT_LOGIC, f"{message}Update this checkout, or correct the field")
    missing = missing_sections(state, schema)
    unproved = [name for name in HISTORY_SECTIONS if name in missing]
    if unproved and not history_checked:
        message = (
            f"{', '.join(unproved)} may have history that an empty section hides. Look for a "
            "launch with no recorded worker, train entries and tier incidents in the finished "
            "history and the issues. If there are none, run the command again with "
            "--history-checked"
        )
        raise LoopError(EXIT_LOGIC, message)
    added = [name for name in missing if "default" in fields[name]]
    state.update({name: fields[name]["default"] for name in added})
    return added, [name for name in missing if name not in state]


def cmd_pin(args: argparse.Namespace) -> tuple[int, JsonObject]:
    if not args.cycle.strip():
        # Every later cycle would match the blank ID and keep this pin.
        message = "--cycle is empty. Pass the ID of this cycle, and check that its variable is set"
        raise LoopError(EXIT_CONFIG, message)
    state = load_state(args.state_file)
    resolve = partial(config_version, args.repo, args.commit)
    result = pin(state.data, args.cycle, resolve, utc_now())
    if not args.dry_run and not result["resumed"]:
        save_state(state)
    return EXIT_OK, result


def cmd_check(args: argparse.Namespace) -> tuple[int, JsonObject]:
    problems, warnings = check(load_state(args.state_file).data)
    payload = {"ok": not problems, "problems": problems, "warnings": warnings}
    return EXIT_LOGIC if problems else EXIT_OK, cast("JsonObject", payload)


def cmd_upgrade(args: argparse.Namespace) -> tuple[int, JsonObject]:
    state = load_state(args.state_file)
    before = json.dumps(state.data)
    added, left = upgrade(state.data, history_checked=args.history_checked)
    backup = None
    if json.dumps(state.data) != before and not args.dry_run:
        stamp = utc_now().replace(":", "")
        backup = state.path.with_name(f"{state.path.name}.bak-{stamp}")
        with backup.open("xb") as copy:
            shutil.copymode(state.path, backup)
            copy.write(state.path.read_bytes())
        save_state(state)
    restore = f"mv {backup} {state.path}" if backup else None
    payload = {"added": added, "set_by_hand": left, "restore": restore}
    return EXIT_OK, cast("JsonObject", payload)


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with one subparser per command.

    Returns:
        The parser.
    """
    parser = argparse.ArgumentParser(description="Pin the dispatcher config and check its state.")
    sub = parser.add_subparsers(dest="command", required=True)
    commands: dict[str, tuple[Handler, str]] = {
        "pin": (cmd_pin, "record the config version that a cycle runs under"),
        "check": (cmd_check, "report where a state record breaks its contract"),
        "upgrade": (cmd_upgrade, "add the missing sections, after a backup"),
    }
    children = {}
    for name, (handler, help_text) in commands.items():
        child = children[name] = sub.add_parser(name, help=help_text, description=help_text)
        child.add_argument(
            "--state-file", type=Path, required=True, help="state JSON or ledger body"
        )
        child.set_defaults(handler=handler)
    pinned = children["pin"]
    pinned.add_argument("--cycle", required=True, help="the cycle ID; the same ID keeps its pin")
    pinned.add_argument("--commit", default="origin/main", help="the fetched commit to pin")
    pinned.add_argument("--repo", type=Path, default=REPO_ROOT, help="the clone to read")
    stated = "state that you looked for launch, train and tier history and found none"
    children["upgrade"].add_argument("--history-checked", action="store_true", help=stated)
    for name in ("pin", "upgrade"):
        children[name].add_argument("--dry-run", action="store_true", help="change no file")
    return parser


def run_cli(parser: argparse.ArgumentParser, argv: Sequence[str] | None) -> int:
    """Run the handler that the parser picks, and print its JSON.

    Returns:
        The ADR-035 exit code. A failure prints its reason on stderr too.
    """
    args = parser.parse_args(argv)
    handler: Handler = args.handler
    try:
        code, payload = handler(args)
    except LoopError as exc:
        cause = f" ({exc.__cause__})" if isinstance(exc.__cause__, OSError | ValueError) else ""
        code, payload = exc.code, {"error": exc.message + cause}
    except OSError as exc:
        code, payload = EXIT_CONFIG, {"error": f"cannot write the state file: {exc}"}
    if payload.get("error"):
        print(payload["error"], file=sys.stderr)
    print(json.dumps(payload, indent=2))
    return code


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command and print its JSON.

    Returns:
        The ADR-035 exit code.
    """
    return run_cli(build_parser(), argv)


if __name__ == "__main__":
    sys.exit(main())
