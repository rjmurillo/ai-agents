"""Shared stubs for the pre_pr main entry point tests.

Used by test_pre_pr_main.py, test_pre_pr_banner_shown.py, and
test_pre_pr_banner_suppressed.py. Those files were split from
tests/test_validation_pre_pr.py (issue #6211) so that xdist ``loadfile``
workers stay balanced; the stubs live here so the three files share one copy.
"""

from __future__ import annotations

import subprocess
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

from scripts.validation.pre_pr import run_all_validations


def sequence_with_passing_gates(failing: str = "") -> tuple[Any, ...]:
    """Every gate in ``_SEQUENCE`` as a passing stub, except ``failing``, which fails.

    The runner tests check the runner, not the gates. A gate that runs for real
    reads the working tree, so one content defect would fail tests that do not
    test that content (issue #7859). ``Generated Artifact Staleness`` also
    rewrites generated files while sibling xdist workers read them (issue #5502).
    Each gate has its own tests, and ``test_pre_pr_sequence_registry.py`` covers
    the registration.
    """
    # pre_pr loads pre_pr_sequence as a flat module for direct script execution.
    # Read through the function so the patch targets that exact module identity.
    sequence = run_all_validations.__globals__["_SEQUENCE"]
    return tuple(
        replace(gate, run=lambda _repo_root, _args, passes=gate.name != failing: passes)
        for gate in sequence
    )


def sequence_with_failing_python_syntax() -> tuple[Any, ...]:
    return sequence_with_passing_gates(failing="Python Syntax (compile gate)")


def healthy_git_run(*args: Any, **kwargs: Any) -> Any:
    """Model a working toolchain: every tool exits 0, git answers plausibly.

    A blanket ``stdout = ""`` makes ``git symbolic-ref --short
    refs/remotes/origin/HEAD`` look like a repository with no remote HEAD, and
    the count-ratchet gate fails closed on exactly that. Answering per command
    keeps these tests on the all-pass path without feeding a branch name to
    every other gate that reads stdout.
    """
    argv = args[0] if args else []
    if "symbolic-ref" in argv:
        stdout = "origin/main"
    elif "rev-parse" in argv or "merge-base" in argv:
        stdout = "0" * 40
    else:
        stdout = ""
    if any(kwargs.get(key) for key in ("text", "encoding", "errors", "universal_newlines")):
        return SimpleNamespace(returncode=0, stdout=stdout, stderr="")
    return SimpleNamespace(returncode=0, stdout=stdout.encode(), stderr=b"")


_NO_PROCESS = "RunBackedPopen starts no process: nothing may signal it"


class RunBackedPopen:
    """``subprocess.Popen`` stand-in that answers through the patched ``subprocess.run``.

    ``_run_subprocess`` starts its child with ``Popen`` so it can kill the whole
    process group on a timeout (#6412). These tests model every external tool
    through one ``subprocess.run`` mock, so the stand-in looks ``subprocess.run``
    up at call time and returns what that mock returns. Install it with
    ``@patch("subprocess.Popen", new=RunBackedPopen)``.
    """

    def __init__(self, args: Any, **_kwargs: Any) -> None:
        self._args = args
        self.returncode: int | None = None

    @property
    def pid(self) -> int:
        raise AssertionError(_NO_PROCESS)

    def kill(self) -> None:
        """Windows stops a child with ``kill`` and reads no pid. Refuse that route too."""
        raise AssertionError(_NO_PROCESS)

    def communicate(self, timeout: float | None = None) -> tuple[str, str]:
        result = subprocess.run(
            self._args,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        self.returncode = result.returncode
        return result.stdout, result.stderr

    def __enter__(self) -> RunBackedPopen:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None
