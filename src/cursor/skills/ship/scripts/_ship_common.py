"""Shared result-line protocol and guards for the ship driver scripts (ADR-127).

Every ship script prints ``KEY: value`` lines and ends on one ``NEXT: <act>``
or ``STOP: <reason> [detail]`` line (ADR-127 decision 4). This module owns
that protocol so the three scripts cannot drift apart:

* values are one line: control characters and Unicode line breaks become
  spaces, and URL userinfo is stripped, so a remote value cannot forge a
  control line or leak a credential;
* stdout stays within 60 lines and 32,000 bytes; overflow goes to a detail
  file in the scratch directory, whose path is printed;
* ``NEXT`` pairs with exit 0 and ``STOP`` with an ADR-035 code 1 to 4;
* ``--output-format json`` emits the ADR-103 envelope with the same keys.

Stdlib only, Python 3.10 floor: the scripts run on the host interpreter under
``python3 -I``, which drops the script directory from ``sys.path``. Each script
loads this file by absolute path, leaving ``sys.path`` alone.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, NoReturn

KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
TOKEN_RE = re.compile(r"^[a-z][a-z0-9-]*$")
MAX_LINES = 60
MAX_BYTES = 32000
# A STOP detail is one line of evidence, never a log. JSON prints it twice
# (Data.STOP and Error.Message), so it is capped well under MAX_BYTES / 2.
MAX_DETAIL_CHARS = 500
# Room kept under the byte cap for the DETAIL_FILE and terminal lines.
_TAIL_RESERVE = 1024

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
EXIT_AUTH = 4
# What ``run`` returns itself: timeout or spent budget, cannot run, not found.
TIMEOUT_CODE = 124
NO_RESULT_CODES = (TIMEOUT_CODE, 126, 127)
_STOP_CODES = (EXIT_LOGIC, EXIT_CONFIG, EXIT_EXTERNAL, EXIT_AUTH)
_ERROR_TYPES = {
    EXIT_LOGIC: "VerificationFailed",
    EXIT_CONFIG: "InvalidParams",
    EXIT_EXTERNAL: "ApiError",
    EXIT_AUTH: "AuthError",
}

OUTPUT_FORMATS = ("json", "human", "auto")
VERSION = "1.0.0"

CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")  # C0, DEL, C1, line breaks
_REF_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}")


def load_sibling(name: str) -> ModuleType:
    if name in sys.modules:
        return sys.modules[name]
    path = Path(__file__).resolve().with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


if TYPE_CHECKING:
    from types import ModuleType

    import _ship_paths as _paths
    import _ship_push_lock as _push_lock
    import _ship_remote as _remote
    import _ship_signals as _signals
    import _ship_windows as _windows
else:
    _remote = load_sibling("_ship_remote")
    _paths = load_sibling("_ship_paths")
    _push_lock = load_sibling("_ship_push_lock")
    _signals = load_sibling("_ship_signals")
    _windows = load_sibling("_ship_windows")
SCRATCH_REL = _paths.SCRATCH_REL
scratch_dir = _paths.scratch_dir
write_private = _paths.write_private
confine_body_file = _paths.confine_body_file
stored_int = _paths.stored_int
push_lock = _push_lock.push_lock
remote_host = _remote.remote_host
classify_host = _remote.classify_host
cmd_rewrites = _windows.cmd_rewrites
on_windows = _windows.on_windows


def clean(value: object) -> str:
    """Return ``value`` as one safe line: no userinfo, no control characters.

    Returns:
        The one-line text, with URL userinfo and control characters removed.
    """
    text = _remote.strip_userinfo(str(value))
    text = CONTROL_RE.sub(" ", text)
    return " ".join(text.split())


class UsageError(Exception):
    """Raised by ``ResultParser`` instead of printing usage and exiting."""


class ResultParser(argparse.ArgumentParser):
    """An argparse parser that never abbreviates and never exits on a bad argument.

    A bad argument becomes ``STOP: bad-arguments`` with exit 2, so the driver
    always sees a terminal line (ADR-127 decision 4 item 7).
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs["allow_abbrev"] = False
        # argparse -h prints usage and exits 0 with no terminal line.
        kwargs["add_help"] = False
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> NoReturn:
        raise UsageError(message)


def add_output_format_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--output-format", choices=OUTPUT_FORMATS, default="auto")


def resolve_format(requested: str) -> str:
    """ADR-103: ``auto`` is ``json`` when stdout is captured, else ``human``.

    Returns:
        ``json`` or ``human``.
    """
    if requested in {"json", "human"}:
        return requested
    try:
        return "human" if sys.stdout.isatty() else "json"
    except (AttributeError, ValueError):
        return "json"


def peek_format(argv: list[str]) -> str:
    """Read ``--output-format`` from raw argv, for output when parsing failed.

    Returns:
        The resolved format of the first valid ``--output-format`` value, else the resolved
        ``auto``.
    """
    for index, arg in enumerate(argv):
        if arg == "--output-format" and index + 1 < len(argv):
            candidate = argv[index + 1]
        elif arg.startswith("--output-format="):
            candidate = arg.split("=", 1)[1]
        else:
            continue
        if candidate in OUTPUT_FORMATS:
            return resolve_format(candidate)
    return resolve_format("auto")


class Result:
    """The ordered result lines and one terminal line of a script run.

    State changes only through ``add``, ``next``, and ``stop``; the
    properties are read-only, so no caller can forge a terminal line or
    rewrite a recorded value.
    """

    __slots__ = ("_exit_code", "_lines", "_reasons", "_script", "_terminal")

    def __init__(self, script: str, reasons: frozenset[str]) -> None:
        self._script = script
        self._reasons = frozenset(reasons)
        self._lines: list[tuple[str, str]] = []
        self._terminal: tuple[str, str] | None = None
        self._exit_code = EXIT_OK

    @property
    def script(self) -> str:
        return self._script

    @property
    def lines(self) -> tuple[tuple[str, str], ...]:
        return tuple(self._lines)

    @property
    def terminal(self) -> tuple[str, str] | None:
        return self._terminal

    @property
    def exit_code(self) -> int:
        return self._exit_code

    def add(self, key: str, value: object) -> Result:
        if not KEY_RE.fullmatch(key) or key in {"NEXT", "STOP"}:
            msg = f"invalid result key: {key!r}"
            raise ValueError(msg)
        self._lines.append((key, clean(value)))
        return self

    def next(self, act: str) -> Result:
        if not TOKEN_RE.fullmatch(act):
            msg = f"invalid NEXT act: {act!r}"
            raise ValueError(msg)
        self._set_terminal(("NEXT", act), EXIT_OK)
        return self

    def stop(self, reason: str, code: int, detail: object = "") -> Result:
        if reason not in self._reasons or not TOKEN_RE.fullmatch(reason):
            msg = f"undeclared STOP reason: {reason!r}"
            raise ValueError(msg)
        if code not in _STOP_CODES:
            msg = f"STOP needs an exit code 1 to 4, got {code}"
            raise ValueError(msg)
        text = clean(detail)
        if len(text) > MAX_DETAIL_CHARS:
            text = text[: MAX_DETAIL_CHARS - 3] + "..."
        self._set_terminal(("STOP", f"{reason} {text}".rstrip()), code)
        return self

    def _set_terminal(self, terminal: tuple[str, str], code: int) -> None:
        if self._terminal is not None:
            msg = "terminal line already set"
            raise ValueError(msg)
        self._terminal = terminal
        self._exit_code = code


def _line_size(line: str) -> int:
    """Bytes one result line costs in the larger of the two formats.

    The JSON form escapes quotes and backslashes, so a line is charged its
    JSON-encoded size. That keeps the byte cap true for both formats
    (ADR-127 decision 4 items 9 and 12).

    Returns:
        The JSON-encoded size of ``line`` in bytes, plus one for the newline.
    """
    return len(json.dumps(line, ensure_ascii=False).encode("utf-8")) + 1


def _capped_lines(result: Result, repo_root: Path | None) -> list[tuple[str, str]]:
    """Return lines within the caps, spilling the full set to a detail file.

    Returns:
        The ``(key, value)`` lines to print, ending in a ``DETAIL_FILE`` line when the caps spilled.
    """
    body = [f"{key}: {value}" for key, value in result.lines]
    terminal = f"{result.terminal[0]}: {result.terminal[1]}" if result.terminal else ""
    total = sum(_line_size(line) for line in body) + _line_size(terminal)
    if len(body) + 1 <= MAX_LINES and total <= MAX_BYTES - _TAIL_RESERVE:
        return list(result.lines)
    kept: list[tuple[str, str]] = []
    used = 0
    budget = MAX_BYTES - _TAIL_RESERVE - _line_size(terminal)
    # The check above guarantees a break: over the line cap, kept stops at
    # MAX_LINES - 2; over the byte cap, the lines alone exceed the budget.
    for (key, value), line in zip(result.lines, body, strict=True):  # pragma: no branch
        size = _line_size(line)
        if len(kept) >= MAX_LINES - 2 or used + size > budget:
            break
        kept.append((key, value))
        used += size
    kept.append(("DETAIL_FILE", write_detail_file(body, repo_root)))
    return kept


def write_detail_file(body: list[str], repo_root: Path | None) -> str:
    """Write every result line to an owner-only scratch file; return its path.

    Returns:
        The file path relative to ``repo_root``, or ``unavailable`` when no file was written.
    """
    if repo_root is None:
        return "unavailable"
    path = write_private(repo_root, "ship-detail", ".txt", "\n".join(body) + "\n")
    return path.relative_to(repo_root.resolve()).as_posix() if path is not None else "unavailable"


def _format(
    result: Result, terminal: tuple[str, str], lines: list[tuple[str, str]], output_format: str
) -> str:
    """Format ``lines`` plus the ``terminal`` line of ``result`` in ``output_format``.

    Returns:
        The text to print: the JSON envelope or the ``KEY: value`` lines, ending in a newline.
    """
    if output_format == "json":
        data: dict[str, str | list[str]] = {}
        for key, value in lines:
            if key in data:
                existing = data[key]
                data[key] = [*existing, value] if isinstance(existing, list) else [existing, value]
            else:
                data[key] = value
        data[terminal[0]] = terminal[1]
        error = None
        if result.exit_code != EXIT_OK:
            error = {
                "Message": terminal[1],
                "Code": result.exit_code,
                "Type": _ERROR_TYPES[result.exit_code],
            }
        envelope = {
            "Success": result.exit_code == EXIT_OK,
            "Data": data,
            "Error": error,
            "Metadata": {
                "Script": result.script,
                "Version": VERSION,
                "Timestamp": datetime.now(timezone.utc).isoformat(),
            },
        }
        return json.dumps(envelope, separators=(",", ":"), ensure_ascii=False) + "\n"
    text = [f"{key}: {value}" for key, value in lines]
    text.append(f"{terminal[0]}: {terminal[1]}")
    return "\n".join(text) + "\n"


def render(result: Result, output_format: str, repo_root: Path | None) -> str:
    """Return the stdout text for ``result`` in ``output_format``, within the caps.

    ``_capped_lines`` spills by an estimate. The final check here measures
    the rendered text itself and drops kept lines into the detail file until
    it fits, so the 32,000-byte cap holds for any input in either format.

    Returns:
        The text to print, never above ``MAX_BYTES`` bytes.

    Raises:
        ValueError: When ``result`` has no terminal line.
    """
    terminal = result.terminal
    if terminal is None:
        msg = "result has no terminal line"
        raise ValueError(msg)
    lines = _capped_lines(result, repo_root)
    text = _format(result, terminal, lines, output_format)
    while len(text.encode("utf-8")) > MAX_BYTES:
        # Defensive: _capped_lines charges JSON size, so it has already spilled here.
        if not any(key == "DETAIL_FILE" for key, _value in lines):  # pragma: no cover
            body = [f"{key}: {value}" for key, value in result.lines]
            lines.append(("DETAIL_FILE", write_detail_file(body, repo_root)))
        droppable = [index for index, (key, _value) in enumerate(lines) if key != "DETAIL_FILE"]
        if not droppable:  # pragma: no cover - a capped terminal line plus the envelope fit alone
            break
        del lines[droppable[-1]]
        text = _format(result, terminal, lines, output_format)
    return text


def emit(result: Result, output_format: str, repo_root: Path | None) -> int:
    """Print ``result`` and return its exit code. ``python3 -I`` ignores
    PYTHONIOENCODING, so a character outside a Windows pipe's code page is
    replaced, never raised, and the terminal line always prints.

    Returns:
        The exit code of ``result``.
    """
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(errors="replace")
    sys.stdout.write(render(result, output_format, repo_root))
    sys.stdout.flush()
    return result.exit_code


@dataclass(frozen=True)
class Completed:
    returncode: int
    stdout: str
    stderr: str


# Variables that would point a child at another repository or host than the
# checkout and its origin (ADR-127 decision 3 item 6). Calls that do not read
# the origin remote, such as gh api, name the host with --hostname instead.
# Git configuration (GIT_CONFIG_*, GIT_SSH_COMMAND) is user setup, not a
# target, and passes through.
CHILD_ENV_DROP = frozenset(
    {
        "GH_REPO",
        "GH_HOST",
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_COMMON_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_NAMESPACE",
    }
)


def child_env() -> dict[str, str]:
    """The environment for child processes, without target-changing variables.

    Returns:
        A copy of ``os.environ`` without the keys in ``CHILD_ENV_DROP``.
    """
    return {key: value for key, value in os.environ.items() if key not in CHILD_ENV_DROP}


# One script run is one agent tool call, which the host kills at 600 seconds.
# Every child call shares this budget, so the run ends on a terminal line.
RUN_BUDGET_SECONDS = 540
_RUN_DEADLINE = time.monotonic() + RUN_BUDGET_SECONDS


# Lines a helper prints after the real cause: they name the failure, not why.
_FOOTER_RE = re.compile(
    r"^(PR creation failed \(exit code|error: failed to push some refs|hint:|To \S)"
)


def cause_line(stderr: str, fallback: str) -> str:
    """The last stderr line that states a cause, skipping helper footer lines.

    Returns:
        The last line of ``stderr`` that is not a footer line; else its last line; else
        ``fallback``.
    """
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    causes = [line for line in lines if not _FOOTER_RE.match(line)]
    return (causes or lines or [fallback])[-1]


def remaining_seconds() -> float:
    """Seconds left in this run's shared budget, or zero once it expires.

    Returns:
        The seconds left, never below zero.
    """
    return max(0.0, _RUN_DEADLINE - time.monotonic())


def run(
    argv: list[str],
    cwd: Path | None = None,
    timeout: float = 120,
    stdin_text: str | None = None,
    env: dict[str, str] | None = None,
    *,
    group: bool = False,
) -> Completed:
    """Run ``argv`` without a shell. A missing binary is 127; a timeout is 124.

    ``env`` extends ``child_env()``. ``group`` starts a POSIX session. Cleanup
    uses ``kill_child``; Windows lookup refuses unsafe ``.cmd`` arguments (126).
    Both deadlines bound the wait. A spent budget returns 124 without spawning.

    Returns:
        The child's ``Completed``, or one with code 124, 126, or 127 when it did not run to an end.
    """
    timeout = min(timeout, remaining_seconds())
    if timeout <= 0:
        return Completed(TIMEOUT_CODE, "", f"{argv[0]}: no time left in the call budget")
    deadline = time.monotonic() + timeout
    if not group:
        return _spawn(argv, cwd, timeout, stdin_text, env, cancel=None, deadline=deadline)
    with _signals.Cancellation() as cancel:
        return _spawn(argv, cwd, timeout, stdin_text, env, cancel=cancel, deadline=deadline)


def _spawn(
    argv: list[str],
    cwd: Path | None,
    timeout: float,
    stdin_text: str | None,
    env: dict[str, str] | None,
    *,
    cancel: _signals.Cancellation | None,
    deadline: float,
) -> Completed:
    """``run`` after the signals are set up; ``cancel`` is set exactly when the child is grouped.

    Returns:
        The child's ``Completed``, or one with code 124, 126, or 127 when it did not run to an end.
    """
    group = cancel is not None
    try:
        command = _windows.command(argv)
        if command is None:
            return Completed(126, "", f"{argv[0]}: refused an argument cmd.exe would rewrite")
        if min(deadline - time.monotonic(), remaining_seconds()) <= 0:
            return Completed(TIMEOUT_CODE, "", f"{argv[0]}: no time left in the call budget")
        with subprocess.Popen(
            command,
            cwd=str(cwd) if cwd is not None else None,
            stdin=subprocess.PIPE if stdin_text is not None else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
            env={**child_env(), **(env or {})},
            start_new_session=group,
        ) as child:
            try:
                if cancel is not None:
                    cancel.arm(child)
                wait = min(deadline - time.monotonic(), remaining_seconds())
                out, err = child.communicate(stdin_text, timeout=max(0.0, wait))
            except subprocess.TimeoutExpired:
                _signals.kill_child(child, cancel)
                return Completed(TIMEOUT_CODE, "", f"{argv[0]}: timed out after {timeout:g}s")
            except BaseException:  # KeyboardInterrupt or a trapped signal: never orphan it
                _signals.kill_child(child, cancel)
                raise
    except FileNotFoundError:
        return Completed(127, "", f"{argv[0]}: not found")
    except OSError as exc:
        # A binary that cannot run is a failed call, never a crash: still STOP.
        return Completed(126, "", f"{argv[0]}: cannot run: {exc.strerror or exc}")
    return Completed(child.returncode, out or "", err or "")


def git(
    args: list[str], cwd: Path | None = None, timeout: float = 60, *, group: bool = False
) -> Completed:
    return run(["git", *args], cwd=cwd, timeout=timeout, group=group)


def repo_root(cwd: Path | None = None) -> Path | None:
    done = git(["rev-parse", "--show-toplevel"], cwd=cwd)
    if done.returncode != 0 or not done.stdout.strip():
        return None
    return Path(done.stdout.strip()).resolve()


def safe_ref(value: str) -> bool:
    """Return whether ``value`` is a plain branch name safe to pass as an argument.

    Returns:
        True when ``value`` passes every rule for a plain branch name.
    """
    return (
        _REF_RE.fullmatch(value) is not None
        and ".." not in value
        and "//" not in value
        and not value.endswith(("/", ".lock", "."))
        and "@{" not in value
    )


def skill_script(skill: str, *parts: str) -> Path:
    """Path of a script in a sibling skill of the same install tree.

    Returns:
        The script path. The file need not exist.
    """
    return Path(__file__).resolve().parents[2].joinpath(skill, "scripts", *parts)


def parse_json(text: str) -> object | None:
    """Parse ``text`` as JSON; return None when it does not parse.

    Returns:
        The parsed value, or None when ``text`` is not valid JSON.
    """
    try:
        value: object = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return None
    return value
