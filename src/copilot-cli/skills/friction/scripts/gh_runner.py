"""Run the github skill's issue scripts from the skill directory beside this one.

Both ``file_issue.py`` and ``read_state.py`` call this module. The runner is a
plain callable so tests inject a fake and never start a process.

Each github script answers with the skill envelope when called with
``--output-format json``: ``{"Success": bool, "Data": {...}, "Error": ...}``.
"""

from __future__ import annotations

import contextlib
import io
import json
import runpy
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, TypedDict, cast

if TYPE_CHECKING:
    import argparse

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
EXIT_AUTH = 4
LAUNCHER_ERROR_PREFIX = "ptk_run:"
ISSUE_SCRIPT_DIR = "skills/github/scripts/issue"
SCRIPT_CONTEXT = "get_issue_context.py"
SCRIPT_RELATIONSHIPS = "get_issue_relationships.py"
SCRIPT_NEW_ISSUE = "new_issue.py"
SCRIPT_SET_LABELS = "set_issue_labels.py"
# This file is <root>/skills/friction/scripts/gh_runner.py, so the github skill sits beside it.
PLUGIN_ROOT = Path(__file__).resolve().parents[3]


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
    """A github skill script failed. ``code`` is the exit code to return.

    ``created`` is the number of an issue the failed script reports it created, or None.
    ``uncertain`` is True when that number is only a candidate (a timed-out create).
    """

    def __init__(
        self,
        script: str,
        detail: str,
        code: int,
        created: int | None = None,
        *,
        uncertain: bool = False,
    ) -> None:
        super().__init__(f"{script}: {detail}")
        self.code = code
        self.created = created
        self.uncertain = uncertain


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
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        detail = f"printed no usable envelope: {text.strip()[:300]}"
        raise GithubScriptError(script, detail, EXIT_EXTERNAL) from exc
    if not success:
        detail = f"reported failure: {text.strip()[:300]}"
        raise GithubScriptError(script, detail, EXIT_EXTERNAL)
    return cast("Data", data)


class CreatedIssue(NamedTuple):
    number: int
    uncertain: bool


def _issue_number(value: int | str | None) -> int | None:
    # A bool, a zero, a negative, a float, and a non-number all read as none.
    text = str(value)
    if not (text.isascii() and text.isdecimal()):
        return None
    return int(text) or None


def _envelope_data(text: str) -> dict:
    # The Data object of an envelope in text, or an empty dict.
    try:
        data = json.loads(text)["Data"]
    except (ValueError, KeyError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _created_in(text: str) -> CreatedIssue | None:
    data = _envelope_data(text)
    sure = _issue_number(data.get("issue_number"))
    if sure is not None:
        return CreatedIssue(sure, uncertain=False)
    candidate = data.get("existing_issue")
    number = _issue_number(candidate.get("number") if isinstance(candidate, dict) else candidate)
    return CreatedIssue(number, uncertain=True) if number is not None else None


def _created_issue(result: RunResult) -> CreatedIssue | None:
    """Find the issue a failed ``new_issue.py`` run says exists, in its failure envelope.

    ``Data.issue_number`` names an issue created before a later step failed (the label or
    milestone step). ``Data.existing_issue`` names an issue a timed-out create may have made,
    so it is only a candidate. Output that is not an envelope with either field reads as none.

    Returns:
        The issue and whether it is only a candidate, or None when the output names none.
    """
    found = [_created_in(text) for text in (result.stdout, result.stderr)]
    return next((issue for issue in found if issue), None)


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
        created = _created_issue(result)
        raise GithubScriptError(
            script,
            detail,
            _failure_code(result),
            created.number if created else None,
            uncertain=bool(created and created.uncertain),
        )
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
        return IssueContext([str(name) for name in context["labels"]], str(context["state"]))
    except (KeyError, TypeError) as exc:
        detail = f"unexpected response shape: {exc!r}"
        raise GithubScriptError(SCRIPT_CONTEXT, detail, EXIT_EXTERNAL) from exc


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
        blocked = [Relation(int(n["number"]), str(n["state"])) for n in data["blocked_by"]]
        found_parent = data.get("parent")
        parent = int(found_parent["number"]) if found_parent else None
        total = int(data["blocked_by_total"]) if "blocked_by_total" in data else len(blocked)
    except (KeyError, TypeError, ValueError) as exc:
        detail = f"unexpected response shape: {exc!r}"
        raise GithubScriptError(SCRIPT_RELATIONSHIPS, detail, EXIT_EXTERNAL) from exc
    if total != len(blocked):
        detail = f"read {len(blocked)} of {total} blockers: the list is truncated"
        raise GithubScriptError(SCRIPT_RELATIONSHIPS, detail, EXIT_EXTERNAL)
    return Relationships(blocked, parent)


def create_issue(runner: Runner, args: Sequence[str]) -> int:
    """Create an issue with ``new_issue.py``.

    Returns:
        The new issue number.

    Raises:
        GithubScriptError: the script failed or answered in an unexpected shape. Its
            ``created`` is set when the failure envelope names an issue that exists.
    """
    created = call_json(runner, SCRIPT_NEW_ISSUE, args)
    try:
        return int(created["number"])
    except (KeyError, TypeError, ValueError) as exc:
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
