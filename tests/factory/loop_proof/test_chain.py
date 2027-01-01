"""The order of the steps in a run, what a run removes before it waits, and what it never keeps."""

from __future__ import annotations

import json
from contextlib import nullcontext
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory.loop_proof import agents, process, registry, sandbox, scenarios
from scripts.factory.loop_proof.chain import Chain, run
from scripts.factory.loop_proof.sandbox import JAIL_HOME, WORKTREES, Sandbox
from tests.factory.factory_helpers import check_contains, check_equal
from tests.factory.loop_proof.cut_checks import CREDENTIAL, check_no_part_of_the_credential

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


GATEWAY = {"ANTHROPIC_BASE_URL": "http://127.0.0.1:1", "ANTHROPIC_AUTH_TOKEN": CREDENTIAL}


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Sandbox:
    """Make a sandbox that knows the gateway and starts no real relay.

    Returns:
        The sandbox. The test must replace ``process.run``.
    """
    monkeypatch.setattr(agents, "gateway", lambda: GATEWAY)
    monkeypatch.setattr(sandbox, "open_gateway", lambda *_: nullcontext(SimpleNamespace(port=1)))
    monkeypatch.setattr(registry, "serving", lambda _: nullcontext())
    made = Sandbox(tmp_path)
    made.link.mkdir()
    return made


@pytest.mark.parametrize(
    ("step", "limits"), [(asked, (500, 500)), (judged, (6000, 1500)), (checked, (1500, 1500))]
)
def test_a_cut_of_an_output_leaves_no_part_of_the_token(
    step: Callable[[Sandbox], str],
    limits: tuple[int, int],
    box: Sandbox,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Each cut keeps the end of the text, and it starts in the middle of the token.
    out, err = (f"{CREDENTIAL}{'y' * (limit - len(CREDENTIAL) // 2)}" for limit in limits)
    monkeypatch.setattr(process, "run", lambda *_: process.Done(1, out, err))
    with box.model(GATEWAY):
        if step is judged:
            monkeypatch.setattr(box, "check", lambda *_: "")
            monkeypatch.setattr(box, "worktree", lambda _: JAIL_HOME)
        shown = step(box)
    check_contains(shown, "yyy")
    check_no_part_of_the_credential(shown)


def test_an_answer_and_a_later_command_hide_the_gateway(
    box: Sandbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = f"{CREDENTIAL} at {GATEWAY['ANTHROPIC_BASE_URL']}"
    good = {"is_error": False, "session_id": "s", "result": said, "modelUsage": {}}
    monkeypatch.setattr(process, "run", lambda *_: process.Done(0, json.dumps(good), ""))
    with box.model({**GATEWAY, "EMPTY": ""}):
        answer = agents.ask(box, agents.WORKER, ("task", JAIL_HOME), {})
    check_equal((answer.session, answer.text), ("s", "[removed] at [removed]"))
    # The evidence is read after the gateway closed.
    check_equal(json.loads(box.check(["true"], JAIL_HOME))["result"], "[removed] at [removed]")


def test_the_gateway_values_have_no_space_around_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in agents.GATEWAY:
        monkeypatch.delenv(name, raising=False)
    config = tmp_path / "settings.json"
    config.write_text(json.dumps({"env": {n: f"{v}\n" for n, v in GATEWAY.items()}}), "utf-8")
    check_equal(agents.gateway(config), GATEWAY)
