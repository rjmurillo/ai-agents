"""Run the github skill's issue scripts through the plugin-root launcher.

Both ``file_issue.py`` and ``read_state.py`` call this module. The runner is a
plain callable so tests inject a fake and never start a process.

Each github script answers with the skill envelope when called with
``--output-format json``: ``{"Success": bool, "Data": {...}, "Error": ...}``.
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, TypedDict, cast

if TYPE_CHECKING:
    import argparse

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
LAUNCHER_ERROR_PREFIX = "ptk_run:"
ISSUE_SCRIPT_DIR = "skills/github/scripts/issue"
SCRIPT_CONTEXT = "get_issue_context.py"
SCRIPT_RELATIONSHIPS = "get_issue_relationships.py"
SCRIPT_NEW_ISSUE = "new_issue.py"
SCRIPT_TIMEOUT_SECONDS = 120
# This file is <root>/skills/friction/scripts/gh_runner.py, and the launcher is <root>/lib/ptk_run.py.
PLUGIN_ROOT = Path(__file__).resolve().parents[3]


class Node(TypedDict):
    number: int
    state: str


class Data(TypedDict, total=False):
    """Fields of the github scripts' ``Data`` object that this skill reads."""

    number: int
    labels: list[str]
    blocked_by: list[Node]
    parent: Node | None


class RunResult(NamedTuple):
    returncode: int
    stdout: str
    stderr: str


Runner = Callable[[str, Sequence[str]], RunResult]


class GithubScriptError(RuntimeError):
    """A github skill script failed. ``code`` is the exit code to return."""

    def __init__(self, script: str, detail: str, code: int) -> None:
        super().__init__(f"{script}: {detail}")
        self.code = code


def parse_args(parser: argparse.ArgumentParser, argv: list[str] | None) -> argparse.Namespace | int:
    """Parse ``argv`` without letting argparse end the process.

    Returns:
        The parsed namespace, or the exit code argparse chose (2 on a usage error).
    """
    try:
        return parser.parse_args(argv)
    except SystemExit as exc:
        return EXIT_CONFIG if exc.code else EXIT_OK


def default_runner(script: str, args: Sequence[str]) -> RunResult:
    """Run ``skills/github/scripts/issue/<script>`` via ``lib/ptk_run.py``.

    Returns:
        The exit code and captured output. A timeout reads as an external failure.
    """
    target = f"{ISSUE_SCRIPT_DIR}/{script}"
    command = [sys.executable, str(PLUGIN_ROOT / "lib" / "ptk_run.py"), target, *args]
    try:
        done = subprocess.run(
            command,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=SCRIPT_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return RunResult(EXIT_EXTERNAL, "", f"timed out after {SCRIPT_TIMEOUT_SECONDS}s")
    return RunResult(done.returncode, done.stdout, done.stderr)


def _failure_code(result: RunResult) -> int:
    if result.returncode == EXIT_CONFIG and result.stderr.startswith(LAUNCHER_ERROR_PREFIX):
        return EXIT_CONFIG
    return EXIT_EXTERNAL


def _parse_data(script: str, text: str) -> Data:
    try:
        envelope = json.loads(text)
        success, data = envelope["Success"], envelope["Data"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        detail = f"printed no usable envelope: {text.strip()[:300]}"
        raise GithubScriptError(script, detail, EXIT_EXTERNAL) from exc
    if not success:
        detail = f"reported failure: {text.strip()[:300]}"
        raise GithubScriptError(script, detail, EXIT_EXTERNAL)
    return cast("Data", data)


def call_json(runner: Runner, script: str, args: Sequence[str]) -> Data:
    """Run one script with JSON output and return the envelope's ``Data``.

    Returns:
        The ``Data`` object of the skill envelope, typed to the fields this skill reads.

    Raises:
        GithubScriptError: non-zero exit, unparseable output, or ``Success`` false.
    """
    result = runner(script, [*args, "--output-format", "json"])
    if result.returncode != 0:
        output = (result.stderr or result.stdout).strip()
        detail = f"exited {result.returncode}: {output}"
        raise GithubScriptError(script, detail, _failure_code(result))
    return _parse_data(script, result.stdout)


class Relation(NamedTuple):
    number: int
    state: str


class Relationships(NamedTuple):
    blocked_by: list[Relation]
    parent: int | None


def read_labels(runner: Runner, scope: Sequence[str]) -> list[str]:
    """Read an issue's label names with ``get_issue_context.py``.

    Returns:
        The label names. The comments and body are never read.

    Raises:
        GithubScriptError: the script failed or answered in an unexpected shape.
    """
    context = call_json(runner, SCRIPT_CONTEXT, scope)
    try:
        return [str(name) for name in context["labels"]]
    except (KeyError, TypeError) as exc:
        detail = f"unexpected response shape: {exc!r}"
        raise GithubScriptError(SCRIPT_CONTEXT, detail, EXIT_EXTERNAL) from exc


def read_relationships(runner: Runner, scope: Sequence[str]) -> Relationships:
    """Read an issue's blocked-by issues and parent with ``get_issue_relationships.py``.

    Returns:
        The blocked-by issues (number and state) and the parent number, if any.

    Raises:
        GithubScriptError: the script failed or answered in an unexpected shape.
    """
    data = call_json(runner, SCRIPT_RELATIONSHIPS, scope)
    try:
        blocked = [Relation(int(n["number"]), str(n["state"])) for n in data["blocked_by"]]
        found_parent = data.get("parent")
        parent = int(found_parent["number"]) if found_parent else None
    except (KeyError, TypeError, ValueError) as exc:
        detail = f"unexpected response shape: {exc!r}"
        raise GithubScriptError(SCRIPT_RELATIONSHIPS, detail, EXIT_EXTERNAL) from exc
    return Relationships(blocked, parent)


def create_issue(runner: Runner, args: Sequence[str]) -> int:
    """Create an issue with ``new_issue.py``.

    Returns:
        The new issue number.

    Raises:
        GithubScriptError: the script failed or answered in an unexpected shape.
    """
    created = call_json(runner, SCRIPT_NEW_ISSUE, args)
    try:
        return int(created["number"])
    except (KeyError, TypeError, ValueError) as exc:
        detail = f"unexpected response shape: {exc!r}"
        raise GithubScriptError(SCRIPT_NEW_ISSUE, detail, EXIT_EXTERNAL) from exc
