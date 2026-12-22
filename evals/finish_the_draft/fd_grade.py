"""Grade one patch: rebuild the draft, apply the patch, and run the hidden tests in a jail."""

from __future__ import annotations

import shutil
import xml.etree.ElementTree as ET
from typing import TYPE_CHECKING

from ..workflow_value import wv_arms
from ..workflow_value.forge import proc
from ..workflow_value.wv_types import Doc, HarnessError
from . import fd_assets, fd_workspace
from .fd_cases import FINISH, git

if TYPE_CHECKING:
    from pathlib import Path

    from .fd_cases import Case

JUNIT = "junit.xml"


def hidden_text(repo: Path, case: Case, rel: str) -> str:
    """Return a hidden test file: the version of the fix, with its registered edits.

    Returns:
        The file text.

    Raises:
        HarnessError: When a registered edit does not match exactly once.
    """
    text = git(repo, "show", f"{case.fix}:{rel}")
    for edit in case.relax:
        if edit["file"] != rel:
            continue
        if text.count(edit["old"]) != 1:
            msg = f"{case.id}: a relax edit of {rel} matches {text.count(edit['old'])} times"
            raise HarnessError(msg)
        text = text.replace(edit["old"], edit["new"])
    return text


def read_units(junit: Path) -> dict[str, bool]:
    """Read a pytest report. A unit is one test function with all of its parameter sets.

    The code under test can write this file, and ``defusedxml`` is not a project
    dependency. So a report with a DTD or an entity is refused before the parser can
    expand it (CWE-611, CWE-776). Pytest writes neither.

    Returns:
        Each unit that ran, mapped to whether every parameter set passed. A skip is left out.
        Empty when the report is refused or damaged, which scores the run 0.
    """
    units: dict[str, bool] = {}
    try:
        text = junit.read_text(encoding="utf-8")
        if "<!doctype" in text.lower() or "<!entity" in text.lower():
            return units
        root = ET.fromstring(text)
    except (UnicodeDecodeError, ET.ParseError):
        return units
    for node in root.iter("testcase"):
        if node.find("skipped") is not None:
            continue
        name = f"{node.get('classname', '')}::{node.get('name', '').partition('[')[0]}"
        passed = node.find("failure") is None and node.find("error") is None
        units[name] = units.get(name, True) and passed
    return units


def run_tests(
    work: Path, files: list[str], assets: wv_arms.Assets, seconds: int
) -> dict[str, bool]:
    """Run test files in a jail with no network and no way to the caller's home.

    Returns:
        The units, empty when pytest wrote no report (a crash or the time limit).
    """
    root = work.parent
    home = root / "grade-home"
    home.mkdir(exist_ok=True)
    env = {
        "HOME": str(home),
        "PATH": f"{assets.venv_bin}:/usr/local/bin:/usr/bin:/bin",
        "PYTHONPATH": str(work),
        "PYTHONDONTWRITEBYTECODE": "1",
        "LANG": "C.UTF-8",
    }
    argv = [assets.python, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts="]
    argv += [f"--junitxml={root / JUNIT}", *files]
    space = wv_arms.JailSpace(writable=root, chdir=work)
    jailed = wv_arms.jail_command(argv, fd_assets.binds(assets, "base"), space)
    proc.run(jailed, work, env, limit=seconds)
    report = root / JUNIT
    try:
        return read_units(report) if report.is_file() and not report.is_symlink() else {}
    except ET.ParseError:
        return {}


def verdict(case: Case, units: dict[str, bool]) -> Doc:
    """Turn test results into the score of one run.

    The score is the share of hidden tests that pass. It is 0 when a test that already passed
    on the draft fails or is gone, because that run broke something that worked.

    Returns:
        The score and the lists that explain it.
    """
    passed = [name for name in case.hidden if units.get(name)]
    others = {name: ok for name, ok in units.items() if name not in {*case.hidden, *case.ignore}}
    broken = sorted(name for name, ok in others.items() if not ok)
    lost = max(0, case.guard - len(others))
    intact = not broken and not lost
    share = len(passed) / len(case.hidden) if case.kind == FINISH else 1.0
    return {
        "score": share if intact else 0.0,
        "one_shot": intact and share == 1.0,
        "harmed": not intact,
        "found": len(passed),
        "hidden": len(case.hidden),
        "broken": broken,
        "lost": lost,
    }


def grade(
    repo: Path, case: Case, patch: Path, assets: wv_arms.Assets, scratch: Path, seconds: int
) -> Doc:
    """Grade `patch` against the draft of `case`. `scratch` is made and removed.

    Returns:
        The result of `verdict`, plus the units that ran under `units`.
    """
    try:
        work = fd_workspace.build(repo, case, scratch)
        if patch.stat().st_size:
            git(work, "apply", "--index", "--binary", "--whitespace=nowarn", str(patch))
        for rel in case.also:
            fd_workspace.overlay(work, rel, git(repo, "show", f"{case.draft}:{rel}"))
        for rel in case.tests:
            fd_workspace.overlay(work, rel, hidden_text(repo, case, rel))
        git(work, "add", "-A")
        git(work, "commit", "-q", "--allow-empty", "-m", "Result")
        units = run_tests(work, [*case.tests, *case.also], assets, seconds)
        return {**verdict(case, units), "units": units}
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def write_fix(repo: Path, case: Case, patch: Path) -> None:
    """Write the reference answer: the diff from the draft to the fix, empty for a control."""
    flags = ("--binary", "--no-renames", "--no-ext-diff", "--no-textconv", f"--output={patch}")
    git(repo, "diff", *flags, case.draft, case.fix)
