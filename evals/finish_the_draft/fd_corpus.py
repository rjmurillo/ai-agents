"""Prove the corpus with no model: the draft must score 0, and the fix must score full marks."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from . import fd_grade
from .fd_cases import FINISH

if TYPE_CHECKING:
    from ..workflow_value.wv_arms import Assets
    from ..workflow_value.wv_types import Doc
    from .fd_cases import Case


def both(repo: Path, case: Case, assets: Assets, cache: Path, seconds: int) -> tuple[Doc, Doc]:
    """Grade the untouched draft and the reference fix of one case.

    Returns:
        The two grades.
    """
    (cache / "check").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f"{case.id}-", dir=cache / "check") as name:
        scratch = Path(name)
        empty, fix = scratch / "empty.diff", scratch / "fix.diff"
        empty.touch()
        fd_grade.write_fix(repo, case, fix)
        draft = fd_grade.grade(repo, case, empty, assets, scratch / "draft", seconds)
        if case.kind != FINISH:
            return draft, draft
        return draft, fd_grade.grade(repo, case, fix, assets, scratch / "fix", seconds)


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
    out = []
    for name, result in (("draft", draft), ("fix", fix)):
        if result["broken"]:
            out.append(
                f"{case.id}: {name}: {len(result['broken'])} guard test(s) fail: {result['broken'][:3]}"
            )
        if result["lost"]:
            out.append(f"{case.id}: {name}: {result['lost']} guard test(s) did not run")
    if case.kind == FINISH:
        if draft["found"]:
            out.append(f"{case.id}: {draft['found']} hidden test(s) pass on the draft")
        if fix["found"] != fix["hidden"]:
            out.append(f"{case.id}: {fix['found']} of {fix['hidden']} hidden tests pass on the fix")
    return out
