"""Grade one patch: rebuild the draft, apply the patch, and run the hidden tests in a jail."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from ..workflow_value import wv_arms
from ..workflow_value.forge import proc
from ..workflow_value.wv_types import Doc, HarnessError
from . import fd_assets, fd_report, fd_workspace
from .fd_cases import FINISH, git

if TYPE_CHECKING:
    from .fd_cases import Case

PLUGIN = Path(__file__).with_name("fd_report.py")


class Bench(NamedTuple):
    """What every grade of a case shares."""

    repo: Path
    assets: wv_arms.Assets
    seconds: int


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


def read_units(report: Path) -> dict[str, bool]:
    """Read what `fd_report` wrote. The code under test can write this file too.

    Returns:
        Each unit that ran, mapped to whether every parameter set passed. A unit
        with a skipped parameter set is left out.
        Empty when there is no report, which scores the run 0.
    """
    if report.is_symlink() or not report.is_file():
        return {}
    lines = report.read_text(encoding="utf-8", errors="replace").splitlines()
    words = {name: word for word, _, name in (line.partition(" ") for line in lines)}
    return {name: word == "pass" for name, word in words.items() if word != fd_report.SKIP}


def run_tests(work: Path, files: list[str], bench: Bench) -> dict[str, bool]:
    """Run test files in a jail with no network and no way to the caller's home.

    Returns:
        The units, empty when pytest wrote no report (a crash or the time limit).
    """
    root = work.parent
    home, plugin, report = root / "grade-home", root / "grade-plugin", root / "report.txt"
    home.mkdir(exist_ok=True)
    plugin.mkdir(exist_ok=True)
    shutil.copyfile(PLUGIN, plugin / PLUGIN.name)
    assets = bench.assets
    env = {
        "HOME": str(home),
        "PATH": f"{assets.venv_bin}:/usr/local/bin:/usr/bin:/bin",
        "PYTHONPATH": f"{plugin}:{work}",
        "PYTHONDONTWRITEBYTECODE": "1",
        "LANG": "C.UTF-8",
        fd_report.TARGET: str(report),
    }
    argv = [assets.python, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts="]
    argv += ["-p", PLUGIN.stem, *files]
    space = wv_arms.JailSpace(writable=root, chdir=work)
    jailed = wv_arms.jail_command(argv, fd_assets.binds(assets, "base"), space)
    proc.run(jailed, work, env, limit=bench.seconds)
    return read_units(report)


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
        "one_shot": intact and len(passed) == len(case.hidden),
        "harmed": not intact,
        "found": len(passed),
        "hidden": len(case.hidden),
        "broken": broken,
        "lost": lost,
    }


def grade(bench: Bench, case: Case, patch: Path, scratch: Path) -> Doc:
    """Grade `patch` against the draft of `case`. `scratch` is made and removed.

    Returns:
        The result of `verdict`, plus the units that ran under `units`.
    """
    repo = bench.repo
    try:
        work = fd_workspace.build(repo, case, scratch)
        if patch.stat().st_size:
            git(work, "apply", "--index", "--binary", "--whitespace=nowarn", str(patch))
        files = {rel: git(repo, "show", f"{case.draft}:{rel}") for rel in case.also}
        files |= {rel: hidden_text(repo, case, rel) for rel in case.tests}
        blocked = [rel for rel in files if not fd_workspace.overlay(work, rel, files[rel])]
        git(work, "add", "-A")
        git(work, "commit", "-q", "--allow-empty", "-m", "Result")
        units = {} if blocked else run_tests(work, [*files], bench)
        return {**verdict(case, units), "units": units}
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def write_fix(repo: Path, case: Case, patch: Path) -> None:
    """Write the reference answer: the diff from the draft to the fix, empty for a control."""
    flags = ("--binary", "--no-renames", "--no-ext-diff", "--no-textconv", f"--output={patch}")
    git(repo, "diff", *flags, case.draft, case.fix)
