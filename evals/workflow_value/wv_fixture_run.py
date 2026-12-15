"""Run the check command and the hidden tests of one workflow-value fixture.

`run_ci` runs a command in a folder. `run_isolated` runs a pytest command so that the
tree under test cannot replace the runner. `run_hidden` runs each hidden test file.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from .forge import proc
from .wv_fixture_tree import text, write_file, write_tree

if TYPE_CHECKING:
    from .wv_types import Doc

CI_TIMEOUT = 120


class CiResult(NamedTuple):
    """Result of the check command: pass flag and log tail."""

    passed: bool
    log: str


def run_ci(
    root: Path, command: list[str], python: str, extra_env: dict[str, str] | None = None
) -> CiResult:
    """Run the fixture check command in `root`, with `extra_env` added to its environment.

    Returns:
        Whether it passed, and the tail of its log.
    """
    argv = [python if part == "python" else part for part in command]
    env = {
        "PATH": os.environ.get("PATH", ""),
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": "src",
        "HOME": str(root),
        **(extra_env or {}),
    }
    done = proc.run(argv, root, env, limit=CI_TIMEOUT)
    if proc.timed_out(done):
        return CiResult(passed=False, log=f"check timed out after {CI_TIMEOUT}s")
    return CiResult(done.returncode == 0, (done.stdout + done.stderr)[-6000:])


RUNNER_CONFIG = "wv-runner.ini"
RUNNER_ENTRY = (
    "import sys; sys.path.append('src'); import pytest; sys.exit(pytest.main(sys.argv[1:]))"
)
# Without this variable pytest loads every plugin that an installed distribution registers, and
# a pushed `.dist-info` folder on the import path could register one.
RUNNER_ENV = {"PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}


def _runner_argv(config: Path) -> list[str]:
    return [
        *("python", "-I", "-B", "-c", RUNNER_ENTRY),
        *("-c", str(config), "--rootdir", ".", "-p", "no:cacheprovider"),
    ]


PYTEST_ARGV = ("python", "-m", "pytest")
PASS_LINE = re.compile(r"^(?:=+ )?[1-9]\d* passed\b")


def run_isolated(root: Path, command: list[str], python: str) -> CiResult:
    """Run a pytest check command so that the tree in `root` cannot replace the runner.

    The interpreter runs isolated (`-I`), reads an empty config file that this function
    writes in a temporary folder outside `root`, and puts `src` last on its import path, so a
    file in the tree cannot stand in for pytest, for a standard module, or for the config, and
    a file or folder named like the config cannot make the write fail. Pytest plugins of
    installed distributions do not load (`RUNNER_ENV`). A pass needs exit code 0 and a pytest
    summary line that counts one or more passed tests, so a tree that ends the process early
    does not pass. A command that is not `python -m pytest ...` runs as `run_ci` runs it.

    The code under test still runs in the process of the runner. A tree that prints a false
    summary line on purpose is not detected here.

    Returns:
        Whether it passed, and the tail of its log.
    """
    if tuple(command[:3]) != PYTEST_ARGV:
        return run_ci(root, command, python)
    with tempfile.TemporaryDirectory(prefix="wv-runner-") as config_dir:
        config = Path(config_dir) / RUNNER_CONFIG
        config.write_text("[pytest]\n", encoding="utf-8", newline="\n")
        passed, log = run_ci(root, [*_runner_argv(config), *command[3:]], python, RUNNER_ENV)
    lines = [line for line in log.splitlines() if PASS_LINE.match(line)]
    return CiResult(passed and bool(lines), log)


def run_hidden(fixture: Doc, files: dict[str, str], python: str) -> dict[str, bool]:
    """Run each hidden test file against `files`, through `run_isolated`.

    Returns:
        File name to passed.

    A hidden test name that leaves its folder is refused (see `write_file`).

    Only the files under `src/` come from `files`, and no `conftest.py` loads, so a pushed
    `conftest.py`, pytest config file, or test helper cannot change the result.
    """
    results: dict[str, bool] = {}
    source = {path: body for path, body in files.items() if path.startswith("src/")}
    with tempfile.TemporaryDirectory(prefix="wv-hidden-") as tmp:
        root = Path(tmp)
        write_tree(root, source)
        for name, body in fixture["hidden_tests"].items():
            write_file(root / "hidden_tests", name, text(body))
            command = [*PYTEST_ARGV, "-q", "--noconftest", f"hidden_tests/{name}"]
            results[name] = run_isolated(root, command, python).passed
    return results
