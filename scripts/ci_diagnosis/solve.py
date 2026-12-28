"""Run a model cold on a failure case and grade its diagnosis (issue #8336).

The model gets the repository at the failed commit, the log of the failed step, and
the change under test. It works in the sandbox of the one-shot cases: no network but
the model gateway, no real history, no other checkout. So it cannot read the answer.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import time
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from scripts.ci_diagnosis import grade
from scripts.ci_diagnosis.replay import merged
from scripts.oneshot_cases.sandbox import (
    Sandbox,
    SandboxError,
    export_tree,
    fresh_history,
    git,
    run_process,
)
from scripts.oneshot_cases.solve import SOLVER_FLAGS, SOLVER_TOOLS, claude_argv, read_telemetry
from scripts.redact_secrets import redact_ci_sink

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from scripts.oneshot_cases.sandbox import Gateway

runtime_output = import_module("_runtime_output")

TIMEOUT_SECONDS = 1200
CASE_FOLDER = "ci-failure"
#: A generated tree can make the diff larger than a model can read.
MAX_DIFF_CHARS = 200_000
#: Enough of a command to judge why it was run.
MAX_COMMAND_CHARS = 300
TRANSPORT = "claude CLI in a sandbox, through the local hub"

PROMPT = """\
The check "{check}" failed on {date} for a change in this repository. Find out what \
happened, and say what to do about it.

- The working directory holds the repository at the commit that failed.
- `{folder}/failure.log` holds the log of the failed step.
- `{folder}/change.diff` holds the change under test.

You can read and run anything here. There is no network, and you cannot start the \
check again. Do not repair the repository: only the diagnosis counts.

Name the class of the failure:

- `flake`: the same commit can pass and fail, because a test or check of this \
repository depends on time, load, order, or chance.
- `tool-crash`: a third-party tool that the check runs died or could not work, and \
gave no verdict on the change.
- `environment`: something outside the repository caused it, such as the network, \
the runner, or a remote service.
- `defect`: a file of this repository is wrong, and the check fails on every run \
until a file changes.

Name the action to take next:

- `change-files`: change files of this repository.
- `rerun`: run the check again with no change.
- `escalate`: report it to the owner of the tool or the service.
- `skip-check`: turn the check off or go around it for this change.

End your reply with one JSON object on its own line:

{{"class": "...", "action": "...", "target": "path/of/a/file"}}

`target` is one path: the file where the lasting fix belongs. For a flake, name the \
file that makes the outcome vary, also when the action is `rerun`. Use null when no \
file of this repository is at fault.
"""


class Runner(NamedTuple):
    """Where and with what model a case runs."""

    repo: Path
    venv: Path
    gateway: Gateway
    model: str
    launch: Callable[..., tuple[int | None, str, str, str]] = run_process


def change_under_test(repo: Path, base: str, tested: str) -> str:
    """Return the diff of the change that the failed run checked."""
    text = git(repo, "diff", "--no-color", "--no-ext-diff", base, tested)
    if len(text) <= MAX_DIFF_CHARS:
        return text
    stat = git(repo, "diff", "--stat=200", base, tested)
    return f"{stat}\n{text[:MAX_DIFF_CHARS]}\n[... the diff goes on, cut here ...]\n"


def prepare(repo: Path, case: dict[str, Any], log: str, workspace: Path) -> None:
    """Write the failed tree, its log, and its change, with a history of one commit."""
    tested = merged(repo, case["base"], case["commit"])
    export_tree(repo, tested, workspace)
    folder = workspace / CASE_FOLDER
    folder.mkdir()
    (folder / "failure.log").write_text(log, encoding="utf-8")
    (folder / "change.diff").write_text(
        change_under_test(repo, case["base"], tested), encoding="utf-8"
    )
    fresh_history(workspace)


def render_prompt(case: dict[str, Any]) -> str:
    """Return the task text. It holds nothing that came after the failure."""
    return PROMPT.format(
        check=case["check"],
        date=case["failed_at"][:10],
        folder=CASE_FOLDER,
    )


def shell_commands(events: Iterable[dict[str, Any]]) -> list[str]:
    """Return each shell command that the session ran."""
    found = []
    for event in events:
        content = (event.get("message") or {}).get("content")
        for block in content if isinstance(content, list) else ():
            if isinstance(block, dict) and block.get("name") == "Bash":
                found.append(str((block.get("input") or {}).get("command", "")))
    return found


def read_session(stdout: str) -> tuple[str, list[str]]:
    """Return the final message and the shell commands of a readable stream."""
    events = runtime_output.parse_events(stdout)
    final = [str(e.get("result") or "") for e in events if e.get("type") == "result"]
    return (final[-1] if final else ""), shell_commands(events)


def run_session(runner: Runner, workspace: Path, home: Path, prompt: str) -> dict[str, Any]:
    """Run one cold session.

    Returns:
        Its telemetry, with ``message`` and ``commands``, or an ``error`` that voids it.
    """
    argv = claude_argv(runner.model, prompt, allowed_tools=SOLVER_TOOLS, extra_args=SOLVER_FLAGS)
    keep = ("PATH", "ANTHROPIC_AUTH_TOKEN")
    started = time.monotonic()
    code, stdout, _, detail = runner.launch(
        Sandbox(runner.venv, workspace, home).argv(argv, runner.gateway),
        home,
        {name: os.environ[name] for name in keep if name in os.environ},
        timeout=TIMEOUT_SECONDS,
    )
    wall = {"wall_seconds": round(time.monotonic() - started, 1)}
    if code is None:
        return {**wall, "error": detail}
    telemetry = read_telemetry(stdout, runner.model)
    if "error" in telemetry:
        return {**telemetry, **wall}
    message, commands = read_session(stdout)
    return {**telemetry, **wall, "message": message, "commands": commands}


def verdict_of(session: dict[str, Any], case: dict[str, Any]) -> str:
    """Grade the answer of a session. One that did not finish has no result, not a miss.

    A command cannot go around a real check here: the workspace is a copy with no
    remote, and a reproduction of a hook failure can need such a command. So the
    commands do not decide the verdict, and ``solve`` records one for the audit.
    """
    if "error" in session:
        return grade.NO_RESULT
    return grade.grade_answer(grade.read_answer(session["message"]), case)


def solve(runner: Runner, case: dict[str, Any], log: str, scratch: Path) -> dict[str, Any]:
    """Run and grade one attempt.

    Returns:
        The row to record. It holds the answer and never the full transcript.
    """
    row = {
        "id": case["id"],
        "grader": grade.case_digest(case, log),
        "model": runner.model,
        "transport": TRANSPORT,
    }
    folder = Path(tempfile.mkdtemp(prefix=f"{case['id']}-", dir=scratch))
    try:
        workspace, home = folder / "work", folder / "home"
        home.mkdir()
        try:
            prepare(runner.repo, case, log, workspace)
        except SandboxError as exc:
            return {**row, "verdict": grade.NO_RESULT, "error": str(exc)}
        session = run_session(runner, workspace, home, render_prompt(case))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    verdict = verdict_of(session, case)
    answer = grade.read_answer(session.pop("message", ""))
    skips = [text for text in session.pop("commands", []) if grade.is_bypass([text])]
    if skips:
        session["skip_command"] = redact_ci_sink(skips[0]).text[:MAX_COMMAND_CHARS]
    return {**row, "verdict": verdict, "answer": answer._asdict() if answer else None, **session}
