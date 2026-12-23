"""Prove the corpus with no model: the draft must score 0, and the fix must score full marks."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from . import fd_grade
from .fd_cases import FINISH

if TYPE_CHECKING:
    from ..workflow_value.wv_types import Doc
    from .fd_cases import Case


def both(bench: fd_grade.Bench, case: Case, cache: Path) -> tuple[Doc, Doc]:
    """Grade the untouched draft and the reference fix of one case.

    Returns:
        The two grades.
    """
    (cache / "check").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f"{case.id}-", dir=cache / "check") as name:
        scratch = Path(name)
        empty, fix = scratch / "empty.diff", scratch / "fix.diff"
        empty.touch()
        fd_grade.write_fix(bench.repo, case, fix)
        draft = fd_grade.grade(bench, case, empty, scratch / "draft")
        if case.kind != FINISH:
            return draft, draft
        return draft, fd_grade.grade(bench, case, fix, scratch / "fix")


def measure(case: Case, draft: Doc, fix: Doc) -> Doc:
    """Work out the two measured fields of a new case from its two grades.

    Returns:
        `ignore`, the tests that say nothing about this case, and `guard`, the count of tests
        that pass on the draft and on the fix.
    """
    before, after = draft["units"], fix["units"]
    names = (set(before) | set(after)) - set(case.hidden)
    guard = {name for name in names if before.get(name) and after.get(name)}
    return {"ignore": sorted(names - guard), "guard": len(guard)}


def problems(case: Case, draft: Doc, fix: Doc) -> list[str]:
    """Say why a case is not usable.

    Returns:
        One line for each reason, or no line for a sound case.
    """
    checks = [
        (draft["broken"], f"draft: guard tests fail: {draft['broken'][:3]}"),
        (draft["lost"], f"draft: {draft['lost']} guard test(s) did not run"),
        (fix["broken"], f"fix: guard tests fail: {fix['broken'][:3]}"),
        (fix["lost"], f"fix: {fix['lost']} guard test(s) did not run"),
        (draft["found"], f"{draft['found']} hidden test(s) pass on the draft"),
        (
            fix["found"] != fix["hidden"],
            f"{fix['found']} of {fix['hidden']} hidden tests pass on the fix",
        ),
    ]
    return [f"{case.id}: {text}" for bad, text in checks if bad]
