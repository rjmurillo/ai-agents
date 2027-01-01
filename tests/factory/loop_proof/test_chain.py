"""The order of the steps in a run, and what a run removes before it waits."""

from __future__ import annotations

from contextlib import nullcontext
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory.loop_proof import agents, process, scenarios
from scripts.factory.loop_proof.chain import Chain, run
from scripts.factory.loop_proof.sandbox import WORKTREES
from tests.factory.factory_helpers import check_equal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from scripts.factory.loop_proof.sandbox import Sandbox

FIRST = ("prepare", "install", "work", "judge", "cycle")
REMOVED = tuple(f"git worktree remove --force {WORKTREES}/task-{n}" for n in range(4))
SECOND = ("check_page", "work", *REMOVED, "wait 6:05:00", "judge", "cycle")


@pytest.mark.parametrize(("merges", "steps"), [(1, (*FIRST, *SECOND)), (0, FIRST)])
def test_the_task_folders_go_after_the_last_session_and_before_the_wait(
    merges: int, steps: tuple[str, ...], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[str] = []

    def execute(command: Sequence[str], *_: Path | process.Setup) -> process.Done:
        ran.append(" ".join(command))
        return process.Done(0, "", "")

    for step in {*FIRST, "check_page"}:
        monkeypatch.setattr(Chain, step, lambda *_, step=step: ran.append(step))
    monkeypatch.setattr(Chain, "resume", lambda _: "")
    monkeypatch.setattr(Chain, "merged", lambda _: bool(merges))
    monkeypatch.setattr(agents, "gateway", dict)
    (tmp_path / "cycle-prompt.md").write_text("cycle", encoding="utf-8")
    box = SimpleNamespace(
        root=tmp_path, execute=execute, github=nullcontext, model=lambda _: nullcontext()
    )
    fixable = scenarios.SCENARIOS["fixable"]
    chain = Chain(cast("Sandbox", box), fixable, "x", lambda time: ran.append(f"wait {time}"))
    run(chain, tmp_path)
    check_equal(tuple(ran), steps)
