"""The order of the steps in a run, what a run removes before it waits, and what it never keeps."""

from __future__ import annotations

from contextlib import nullcontext
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory.loop_proof import agents, process, sandbox, scenarios
from scripts.factory.loop_proof.chain import Chain, run
from scripts.factory.loop_proof.sandbox import JAIL_HOME, WORKTREES, Sandbox
from tests.factory.factory_helpers import check_contains, check_equal
from tests.factory.loop_proof.conftest import TOKEN, check_no_part_of_the_token

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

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


def asked(box: Sandbox) -> str:
    return agents.ask(box, agents.WORKER, ("task", JAIL_HOME), {}).error


def judged(box: Sandbox) -> str:
    chain = Chain(box, scenarios.SCENARIOS["fixable"], "x")
    chain.judge()
    return f"{chain.log[0]['out']} {chain.log[0]['err']}"


def checked(box: Sandbox) -> str:
    with pytest.raises(process.ProgramError) as caught:
        box.check(["true"], JAIL_HOME)
    return str(caught.value)


@pytest.mark.parametrize(
    ("step", "limits"), [(asked, (500, 500)), (judged, (6000, 1500)), (checked, (1500, 1500))]
)
def test_a_cut_of_an_output_leaves_no_part_of_the_token(
    step: Callable[[Sandbox], str],
    limits: tuple[int, int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    held = {"ANTHROPIC_BASE_URL": "http://127.0.0.1:1", "ANTHROPIC_AUTH_TOKEN": TOKEN}
    # Each cut keeps the end of the text, and it starts in the middle of the token.
    out, err = (f"{TOKEN}{'y' * (limit - len(TOKEN) // 2)}" for limit in limits)
    monkeypatch.setattr(agents, "gateway", lambda: held)
    monkeypatch.setattr(process, "run", lambda *_: process.Done(1, out, err))
    monkeypatch.setattr(sandbox, "open_gateway", lambda *_: nullcontext(SimpleNamespace(port=1)))
    monkeypatch.setattr(sandbox.registry, "serving", lambda _: nullcontext())
    box = Sandbox(tmp_path)
    box.link.mkdir()
    with box.model(held):
        if step is judged:
            monkeypatch.setattr(box, "check", lambda *_: "")
            monkeypatch.setattr(box, "worktree", lambda _: JAIL_HOME)
        shown = step(box)
    check_contains(shown, "yyy")
    check_no_part_of_the_token(shown)
