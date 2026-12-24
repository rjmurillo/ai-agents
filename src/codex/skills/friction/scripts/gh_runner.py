"""Run the github skill's issue scripts from the skill directory beside this one.

Both ``file_issue.py`` and ``read_state.py`` call this module. The runner is a
plain callable so tests inject a fake and never start a process.

Each github script answers with the skill envelope when called with
``--output-format json``: ``{"Success": bool, "Data": {...}, "Error": ...}``.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import runpy
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, TypedDict, cast

if TYPE_CHECKING:
    from types import ModuleType

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
EXIT_AUTH = 4
LAUNCHER_ERROR_PREFIX = "ptk_run:"
ISSUE_STATES = frozenset({"OPEN", "CLOSED"})
ISSUE_SCRIPT_DIR = "skills/github/scripts/issue"
SCRIPT_CONTEXT = "get_issue_context.py"
SCRIPT_RELATIONSHIPS = "get_issue_relationships.py"
SCRIPT_NEW_ISSUE = "new_issue.py"
PROVENANCE = "issue_provenance.py"
SCRIPT_SET_LABELS = "set_issue_labels.py"
# This file is <root>/skills/friction/scripts/gh_runner.py, so the github skill sits beside it.
PLUGIN_ROOT = Path(__file__).resolve().parents[3]

# What json.loads can return. The shape checks below take it so a bad value is a typed input.
JsonValue = dict[str, "JsonValue"] | list["JsonValue"] | str | int | float | bool | None


class Node(TypedDict):
    number: int
    state: str


class Data(TypedDict, total=False):
    """Fields of the github scripts' ``Data`` object that this skill reads."""

    number: int
    state: str
    labels: list[str]
    blocked_by: list[Node]
    blocked_by_total: int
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


class CreateFailedError(GithubScriptError):
    """``new_issue.py`` failed, and the issue may exist anyway.

    ``created`` is the number the error envelope named in ``issue_number``: the issue exists
    and labeling failed afterward. ``existing`` is the number it named in
    ``existing_issue`` (an issue with the same title, created after the request started).
    ``milestone_check_failed`` marks a failure that occurred before creation.
    """

    def __init__(
        self,
        detail: str,
        code: int,
        existing: int | None,
        created: int | None,
        *,
        milestone_check_failed: bool,
    ) -> None:
        super().__init__(SCRIPT_NEW_ISSUE, detail, code)
        self.existing = existing
        self.created = created
        self.milestone_check_failed = milestone_check_failed


def issue_number_arg(text: str) -> int:
    """Parse an issue number for argparse, so a bad one is a usage error (exit 2) before any call.

    Returns:
        The number, 1 or more.

    Raises:
        argparse.ArgumentTypeError: ``text`` is not a whole number of 1 or more.
    """
    try:
        number = int(text)
    except ValueError:
        number = 0
    if number < 1:
        message = f"issue number must be a whole number of 1 or more, got {text!r}"
        raise argparse.ArgumentTypeError(message)
    return number


def parse_args(parser: argparse.ArgumentParser, argv: list[str] | None) -> argparse.Namespace | int:
    """Parse ``argv`` without letting argparse end the process.

    Returns:
        The parsed namespace, or the exit code argparse chose (2 on a usage error).
    """
    try:
        return parser.parse_args(argv)
    except SystemExit as exc:
        return EXIT_CONFIG if exc.code else EXIT_OK


def _exit_code(code: int | str | None) -> int:
    """Map a ``SystemExit`` payload to an exit code, as the interpreter does.

    Returns:
        0 for None, the integer itself, or 1 for any other payload.
    """
    if code is None:
        return EXIT_OK
    return code if isinstance(code, int) else 1


def default_runner(script: str, args: Sequence[str], root: Path = PLUGIN_ROOT) -> RunResult:
    """Run ``skills/github/scripts/issue/<script>`` in this process and capture its output.

    The script runs as ``__main__`` with the given argv. Its stdout, stderr, and
    ``SystemExit`` code come back as the result, and ``sys.argv`` and ``sys.path``
    are restored afterward. A script that cannot load reads as a config error. Any
    other exception the script raises becomes a ``GithubScriptError`` with code 3,
    so the caller keeps the exit-code contract and never sees a traceback.

    Returns:
        The exit code and the captured output.

    Raises:
        GithubScriptError: the script raised an exception other than ``SystemExit``
            or a load failure. ``code`` is 3 (external).
    """
    target = root / ISSUE_SCRIPT_DIR / script
    out, err = io.StringIO(), io.StringIO()
    saved_argv, saved_path = sys.argv, list(sys.path)
    sys.argv = [str(target), *args]
    code = EXIT_OK
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            runpy.run_path(str(target), run_name="__main__")
    except SystemExit as exc:
        code = _exit_code(exc.code)
    except (OSError, ImportError, RuntimeError) as exc:
        return RunResult(EXIT_CONFIG, "", f"{LAUNCHER_ERROR_PREFIX} cannot run {script}: {exc}")
    except Exception as exc:
        detail = f"{LAUNCHER_ERROR_PREFIX} {script} raised {type(exc).__name__}: {exc}"
        raise GithubScriptError(script, detail, EXIT_EXTERNAL) from exc
    finally:
        sys.argv = saved_argv
        sys.path[:] = saved_path
    return RunResult(code, out.getvalue(), err.getvalue())


def issue_provenance() -> ModuleType:
    """Load the github skill's ``issue_provenance.py``, which ``new_issue.py`` builds text with.

    Returns:
        The module, under a private name.

    Raises:
        GithubScriptError: the file does not load. ``code`` is 2 (config).
    """
    path = PLUGIN_ROOT / ISSUE_SCRIPT_DIR / PROVENANCE
    spec = importlib.util.spec_from_file_location("friction_issue_provenance", path)
    if spec is None or spec.loader is None:
        raise GithubScriptError(PROVENANCE, f"cannot load {path}", EXIT_CONFIG)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except (OSError, ImportError) as exc:
        raise GithubScriptError(PROVENANCE, f"cannot load {path}: {exc}", EXIT_CONFIG) from exc
    return module


def _failure_code(result: RunResult) -> int:
    # The github scripts follow ADR-035: 2 is usage or config and 4 is auth. Both keep
    # their code, so the caller can tell a fix-your-setup failure from a retry. Every
    # other non-zero code (1, 3, a signal, a missing interpreter) is external: 3.
    if result.returncode in {EXIT_CONFIG, EXIT_AUTH}:
        return result.returncode
    return EXIT_EXTERNAL


def _parse_data(script: str, text: str) -> Data:
    try:
        envelope = json.loads(text)
        success, data = envelope["Success"], envelope["Data"]
    # ValueError covers JSONDecodeError and an integer past the decoder's digit limit.
    except (ValueError, KeyError, TypeError) as exc:
        detail = f"printed no usable envelope: {text.strip()[:300]}"
        raise GithubScriptError(script, detail, EXIT_EXTERNAL) from exc
    # "false" is a nonempty string and truthy: only the JSON literal true is a success.
    if json.dumps(success) != "true":
        detail = f"reported failure: {text.strip()[:300]}"
        raise GithubScriptError(script, detail, EXIT_EXTERNAL)
    if not isinstance(data, dict):
        detail = f"answered success with Data that is not an object: {text.strip()[:300]}"
        raise GithubScriptError(script, detail, EXIT_EXTERNAL)
    return cast("Data", data)


def call_json(runner: Runner, script: str, args: Sequence[str]) -> Data:
    """Run one script with JSON output and return the envelope's ``Data``.

    Returns:
        The ``Data`` object of the skill envelope, typed to the fields this skill reads.

    Raises:
        GithubScriptError: non-zero exit, unparseable output, ``Success`` other than the
            boolean true, or ``Data`` that is not an object.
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


class IssueContext(NamedTuple):
    labels: list[str]
    state: str


def read_context(runner: Runner, scope: Sequence[str]) -> IssueContext:
    """Read an issue's label names and state with ``get_issue_context.py``.

    Returns:
        The label names and the issue state (``OPEN`` or ``CLOSED``). The comments and
        body are never read.

    Raises:
        GithubScriptError: the script failed or answered in an unexpected shape.
    """
    context = call_json(runner, SCRIPT_CONTEXT, scope)
    try:
        labels, state = context["labels"], context["state"]
    except KeyError as exc:
        detail = f"unexpected response shape: {exc!r}"
        raise GithubScriptError(SCRIPT_CONTEXT, detail, EXIT_EXTERNAL) from exc
    # A string would iterate as characters, and a state outside the two values would
    # classify the issue wrongly, so both fail instead of reading as a state.
    if not isinstance(labels, list) or not all(isinstance(name, str) for name in labels):
        detail = f"unexpected response shape: labels is not a list of strings: {labels!r:.200}"
        raise GithubScriptError(SCRIPT_CONTEXT, detail, EXIT_EXTERNAL)
    if not isinstance(state, str) or state not in ISSUE_STATES:
        detail = f"unexpected response shape: state is not OPEN or CLOSED: {state!r:.80}"
        raise GithubScriptError(SCRIPT_CONTEXT, detail, EXIT_EXTERNAL)
    return IssueContext(list(labels), state)


def _json_integer(value: JsonValue) -> int | None:
    """Read ``value`` as a JSON integer token.

    A bool serializes as ``true`` or ``false`` and a float keeps its point, so neither
    is read as an issue number or a count.

    Returns:
        The integer, or None when the JSON token is not an integer.
    """
    token = json.dumps(value)
    return int(token) if token.removeprefix("-").isdigit() else None


def _issue_number(value: JsonValue, what: str) -> int:
    number = _json_integer(value)
    if number is None or number < 1:
        message = f"{what} is not a positive whole number: {value!r:.40}"
        raise ValueError(message)
    return number


def _relation(node: Node | JsonValue) -> Relation:
    if not isinstance(node, dict):
        message = f"blocker is not an object: {node!r:.80}"
        raise TypeError(message)
    state = node.get("state")
    if not isinstance(state, str) or state not in ISSUE_STATES:
        message = f"blocker state is not OPEN or CLOSED: {state!r:.40}"
        raise ValueError(message)
    return Relation(_issue_number(node.get("number"), "blocker number"), state)


def _blocked_by(data: Data) -> tuple[list[Relation], int]:
    # The blockers read, and the count the script says exist.
    raw = data.get("blocked_by")
    if not isinstance(raw, list):
        message = f"blocked_by is not a list: {raw!r:.80}"
        raise TypeError(message)
    blocked = [_relation(node) for node in raw]
    if "blocked_by_total" not in data:
        return blocked, len(blocked)
    raw_total = data["blocked_by_total"]
    total = _json_integer(raw_total)
    if total is None or total < 0:
        message = f"blocked_by_total is not a whole number of 0 or more: {raw_total!r:.40}"
        raise ValueError(message)
    return blocked, total


def _parent_number(data: Data) -> int | None:
    if "parent" not in data or data["parent"] is None:
        return None
    found = data["parent"]
    if not isinstance(found, dict):
        message = f"parent is not an object: {found!r:.80}"
        raise TypeError(message)
    return _issue_number(found.get("number"), "parent number")


def read_relationships(runner: Runner, scope: Sequence[str]) -> Relationships:
    """Read an issue's blocked-by issues and parent with ``get_issue_relationships.py``.

    The script returns at most 100 blockers and reports the full count in
    ``blocked_by_total``. When that count differs from the blockers read, the list is
    truncated, and this function fails instead of returning it as complete. A reply
    without ``blocked_by_total`` is read as complete: the script always sends it.

    Returns:
        The blocked-by issues (number and state) and the parent number, if any.

    Raises:
        GithubScriptError: the script failed, answered in an unexpected shape, or
            returned fewer blockers than ``blocked_by_total``.
    """
    data = call_json(runner, SCRIPT_RELATIONSHIPS, scope)
    try:
        blocked, total = _blocked_by(data)
        parent = _parent_number(data)
    except (TypeError, ValueError) as exc:
        detail = f"unexpected response shape: {exc!r}"
        raise GithubScriptError(SCRIPT_RELATIONSHIPS, detail, EXIT_EXTERNAL) from exc
    if total != len(blocked):
        detail = f"read {len(blocked)} of {total} blockers: the list is truncated"
        raise GithubScriptError(SCRIPT_RELATIONSHIPS, detail, EXIT_EXTERNAL)
    return Relationships(blocked, parent)


def _create_error_data(text: str) -> dict[str, JsonValue]:
    try:
        data = json.loads(text)["Data"]
    except (ValueError, KeyError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _positive_number(value: JsonValue) -> int | None:
    number = _json_integer(value)
    return number if number is not None and number > 0 else None


def create_issue(runner: Runner, args: Sequence[str]) -> int:
    """Create an issue with ``new_issue.py``.

    Returns:
        The new issue number.

    Raises:
        CreateFailedError: the script exited non-zero. Its error data can identify a
            created issue, a possible match after timeout, or a failed milestone check.
        GithubScriptError: the script answered in an unexpected shape.
    """
    result = runner(SCRIPT_NEW_ISSUE, [*args, "--output-format", "json"])
    if result.returncode != 0:
        output = (result.stderr or result.stdout).strip()
        detail = f"exited {result.returncode}: {output}"
        data = _create_error_data(result.stdout)
        match = data.get("existing_issue")
        existing = _positive_number(match.get("number")) if isinstance(match, dict) else None
        raise CreateFailedError(
            detail,
            _failure_code(result),
            existing,
            _positive_number(data.get("issue_number")),
            milestone_check_failed=set(data) == {"milestone"}
            and isinstance(data["milestone"], str),
        )
    created = _parse_data(SCRIPT_NEW_ISSUE, result.stdout)
    try:
        return _issue_number(created.get("number"), "created issue number")
    except (TypeError, ValueError) as exc:
        detail = f"unexpected response shape: {exc!r}"
        raise GithubScriptError(SCRIPT_NEW_ISSUE, detail, EXIT_EXTERNAL) from exc


def set_labels(runner: Runner, issue: int, labels: Sequence[str], scope: Sequence[str]) -> None:
    """Apply ``labels`` to an issue with ``set_issue_labels.py``, which creates a missing label.

    ``new_issue.py`` does not: its ``--labels`` step runs ``gh issue edit --add-label``, which
    fails for a label the repository lacks and leaves the new issue without it.
    A script failure surfaces as the ``GithubScriptError`` of ``call_json``.
    """
    call_json(
        runner,
        SCRIPT_SET_LABELS,
        ["--issue", str(issue), "--labels", ",".join(labels), *scope],
    )
