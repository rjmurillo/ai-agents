"""Run recheck steps on a fresh clone of a merge, as separate processes (issue #8520).

The pre-merge tests import the code into one process with fixtures around it. Here each
step is a new process. The steps share one clone and one empty home folder, so state that
a step leaves behind meets the next step the way it does after a restart.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from scripts.recheck.definitions import EACH_FILE
from scripts.recheck.tools import RecheckError, git, redacted

if TYPE_CHECKING:
    from collections.abc import Mapping

    from scripts.recheck.definitions import Definition

STEP_TIMEOUT_SECONDS = 60
TAIL_CHARS = 600
TRACEBACK = "Traceback (most recent call last)"
#: Nothing else crosses into a step: no token, no session variable, no cache folder.
KEPT_VARIABLES = ("PATH", "LANG", "LC_ALL", "SYSTEMROOT")


class StepResult(NamedTuple):
    """One process and what was wrong with it; no problem means it passed."""

    name: str
    problems: tuple[str, ...]
    seconds: float


def clone_at(repo: Path, commit: str, target: Path) -> Path:
    """Make a fresh clone of the repository at one commit."""
    git(repo, "clone", "--quiet", "--no-checkout", "--shared", str(repo.resolve()), str(target))
    git(target, "checkout", "--quiet", "--detach", commit)
    return target


def fill(text: str, places: Mapping[str, str]) -> str:
    """Put the run's paths into a step's text."""
    for name, value in places.items():
        text = text.replace("{" + name + "}", value)
    return text


def step_environment(home: Path) -> dict[str, str]:
    """Return the environment of a step: a clean login on a machine with the tools.

    It sets no ``PYTHONPATH``. A person who starts a command does not have one, and it
    would hide a command that cannot find its own modules.
    """
    kept = {name: os.environ[name] for name in KEPT_VARIABLES if name in os.environ}
    return kept | {"HOME": str(home), "USERPROFILE": str(home)}


def refuse_installed_project() -> None:
    """Make sure that this interpreter does not bring its own copy of the project.

    An editable install points at one checkout. Its modules would answer for the clone.

    Raises:
        RecheckError: The interpreter finds the project from an empty folder.
    """
    probe = "import importlib.util, sys; sys.exit(importlib.util.find_spec('scripts') is not None)"
    with tempfile.TemporaryDirectory(prefix="recheck-") as folder:
        place = Path(folder)
        try:
            done = subprocess.run(
                [sys.executable, "-c", probe],
                cwd=place,
                env=step_environment(place),
                check=False,
                timeout=STEP_TIMEOUT_SECONDS,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            message = f"{sys.executable} did not answer: {exc}"
            raise RecheckError(message) from exc
    if done.returncode:
        message = (
            f"{sys.executable} has the project installed, so it cannot judge a clone; "
            "make an environment with `uv sync --no-install-project`"
        )
        raise RecheckError(message)


def write_inputs(step: Mapping[str, Any], places: Mapping[str, str]) -> None:
    """Write or extend the step's input files, which stay inside its work folder.

    Raises:
        RecheckError: A path leaves the work folder.
    """
    work = Path(places["work"]).resolve()
    for key, mode in (("write", "w"), ("append", "a")):
        for name, text in step.get(key, {}).items():
            path = (work / name).resolve()
            if not path.is_relative_to(work):
                message = f"the input {name!r} leaves the work folder"
                raise RecheckError(message)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open(mode, encoding="utf-8") as handle:
                handle.write(fill(text, places))


def problems_of(expect: Mapping[str, Any], done: subprocess.CompletedProcess[str]) -> list[str]:
    """Compare a finished process with what its step expects."""
    found = []
    wanted = expect.get("exit", 0)
    if done.returncode != wanted:
        found.append(f"exit {done.returncode}, expected {wanted}")
    if TRACEBACK in done.stderr:
        found.append("it printed a traceback")
    for stream, text in (("stdout", done.stdout), ("stderr", done.stderr)):
        found += [
            f"{stream} lacks {part!r}"
            for part in expect.get(f"{stream}_has", [])
            if part not in text
        ]
        found += [
            f"{stream} has {part!r}" for part in expect.get(f"{stream}_lacks", []) if part in text
        ]
    if found:
        # Redact first: a cut token no longer has the shape that the redactor knows.
        text = redacted(done.stderr.strip() or done.stdout.strip())
        found.append("output ends: " + text[-TAIL_CHARS:])
    return found


def run_step(
    step: Mapping[str, Any], places: Mapping[str, str], environment: Mapping[str, str]
) -> StepResult:
    """Run one step as a new process."""
    write_inputs(step, places)
    started = time.monotonic()
    name = fill(step["name"], places)
    try:
        done = subprocess.run(
            [fill(part, places) for part in step["run"]],
            cwd=places["tree"],
            env=dict(environment),
            input=fill(step.get("stdin", ""), places),
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=STEP_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        problems = [f"no result after {STEP_TIMEOUT_SECONDS} s"]
    except OSError as exc:
        message = f"the step {name!r} did not start: {exc}"
        raise RecheckError(message) from exc
    else:
        problems = problems_of(step.get("expect", {}), done)
    # Each run has its own folder. Without the name, two runs of one defect read the same.
    folder = str(Path(places["tree"]).parent)
    problems = [problem.replace(folder, "{folder}") for problem in problems]
    return StepResult(name, tuple(problems), round(time.monotonic() - started, 2))


def files_to_run(definition: Definition, tree: Path, files: list[str]) -> list[str]:
    """Return the files an ``each-file`` definition runs: present, and of the right sort."""
    found = []
    for path in files:
        if not (tree / path).is_file():
            continue
        text = (tree / path).read_text(encoding="utf-8", errors="replace")
        if all(part in text for part in definition.needs_text):
            found.append(path)
    return found


def run_definition(
    definition: Definition, repo: Path, commit: str, files: list[str], scratch: Path | None = None
) -> list[StepResult]:
    """Run every step of a definition on one commit, on a new clone with a new home.

    Returns:
        A result per process; empty when the definition does not apply to the commit.
    """
    with tempfile.TemporaryDirectory(prefix="recheck-", dir=scratch) as folder:
        home, work = Path(folder) / "home", Path(folder) / "work"
        home.mkdir()
        work.mkdir()
        tree = clone_at(repo, commit, Path(folder) / "tree")
        if not all((tree / path).is_file() for path in definition.needs_files):
            return []
        environment = step_environment(home)
        paths = {"python": Path(sys.executable), "tree": tree, "home": home, "work": work}
        places = {name: path.as_posix() for name, path in paths.items()}
        targets = files_to_run(definition, tree, files) if definition.kind == EACH_FILE else [""]
        return [
            run_step(step, places | {"file": target}, environment)
            for target in targets
            for step in definition.steps
        ]
