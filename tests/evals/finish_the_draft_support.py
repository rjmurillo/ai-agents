"""What the finish-the-draft tests share: a stand-in for one paid run."""

from __future__ import annotations

from typing import TYPE_CHECKING

from evals.finish_the_draft import fd_run

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc

MODEL = "claude-sonnet-5-5"
CAP = 3.0


def fake_attempt(
    void: str | None, cost: float | None
) -> Callable[[fd_run.Setup, fd_run.Cell, Path], Doc]:
    """Make a replacement for `fd_run.attempt` that starts no session.

    Returns:
        A function that writes an empty patch and a record with this end and this cost.
    """

    def attempt(_setup: fd_run.Setup, cell: fd_run.Cell, folder: Path) -> Doc:
        folder.mkdir(parents=True)
        (folder / fd_run.PATCH).touch()
        record: Doc = {"case": cell.case.id, "arm": cell.arm, "rep": cell.rep}
        record |= {"void": void, "cost_usd": cost, "seconds": 1.0}
        record |= {"changed_lines": 3, "stopped_by": None, "skills_used": []}
        fd_run.write_json(folder / fd_run.RECORD, record)
        return record

    return attempt
