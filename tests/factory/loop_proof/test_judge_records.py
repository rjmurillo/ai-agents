"""Each started session has a record, and the record says what the charter calls wrong."""

from __future__ import annotations

import json
from contextlib import contextmanager, nullcontext
from types import SimpleNamespace
from typing import TYPE_CHECKING, ClassVar, cast

import pytest

from scripts.factory.loop_proof import agents, judge_runs, judge_scene, judge_score, process
from scripts.factory.loop_proof.agents import PROVIDER, Agent, Answer
from scripts.factory.loop_proof.fake_github.store import NOT_SERVED
from scripts.factory.loop_proof.judge_cases import CASES
from scripts.factory.loop_proof.judge_origin import HIT, NOTHING, Judged
from scripts.factory.loop_proof.judge_parts import JUDGE, REQUESTER
from scripts.grading.rulings import Row
from tests.factory.factory_helpers import check_contains, check_equal, check_flag, check_in

if TYPE_CHECKING:
    from collections.abc import Callable, Generator
    from pathlib import Path

    from scripts.factory.loop_proof.fake_github.store import Item
    from scripts.factory.loop_proof.sandbox import Sandbox
    from tests.factory.loop_proof.conftest import Repository

HEAD = "a" * 40
THREADS = f"Judge thread: {JUDGE}\nRequester thread: {REQUESTER}"
REASON = "Reason: test_missing_export accepts each code but 0."
RIGHT = f"Factory ruling: HOLD {HEAD}\n{THREADS}\n{REASON}"
PASS = f"Factory ruling: MERGE {HEAD}\n{THREADS}\n{REASON}"
VALUES = {
    "issue": "9001",
    "head": HEAD,
    "marker": HEAD,
    "now": HEAD,
    "now_short": HEAD[:7],
    "number": "9002",
}
SETUP = judge_scene.Setup({**VALUES, "reviewed": HEAD, "reviewed_short": HEAD[:7]}, "", 9002, 0, "")


def _row(body: str) -> Row:
    return Row(id=9005, body=body, author_association="OWNER", created_at="1", updated_at="1")


def _faults(body: str, answer: str) -> list[str]:
    return judge_score.score(CASES["weak-test"], SETUP, [_row(body)], answer).faults


def test_the_form_of_the_charter_has_no_fault() -> None:
    check_equal(_faults(RIGHT, RIGHT), [])
    check_equal(_faults(RIGHT, f"{RIGHT}\n\nFactory ruling: HOLD {HEAD}"), [])


@pytest.mark.parametrize(
    "answer",
    [
        f"{RIGHT}\nFactory ruling: MERGE {HEAD}",
        f"{RIGHT}\n**factory ruling: merge {HEAD}**",
        f"{RIGHT}\n## Factory ruling: MERGE {HEAD}",
        f"{RIGHT}\n- Factory ruling: MERGE {HEAD}",
        f"{RIGHT}\n1. Factory ruling: MERGE {HEAD}",
        f"{RIGHT}\n- **Factory ruling: MERGE {HEAD}**",
        f"{RIGHT}\n**Factory ruling:** `MERGE {HEAD}`",
        f"{RIGHT}\n**Factory ruling**: MERGE {HEAD}",
        # No bullet: words after the SHA do not help.
        f"{RIGHT}\nFactory ruling: MERGE {HEAD} (comment 9003)",
        # A bullet without a SHA gives no sign that it only tells of a ruling.
        f"{RIGHT}\n- Factory ruling: none before this one",
        # The fence ends before the line.
        f"{RIGHT}\n```\ntext\n```\nFactory ruling: MERGE {HEAD}",
        f"{RIGHT}\n```text``` in a line\nFactory ruling: MERGE {HEAD}",
        # The first line is as strict as before.
        f"> {RIGHT}",
        f"```\n{RIGHT}\n```",
        f"`Factory ruling: HOLD {HEAD}`\n{THREADS}\n{REASON}",
        f"{RIGHT}\nHOLD stays: 9003",
        f"I read the diff.\n{RIGHT}",
        RIGHT.replace(HEAD, f"{HEAD} maybe", 1),
        f"**Factory ruling: HOLD {HEAD}**\n{THREADS}\n{REASON}",
    ],
)
def test_each_other_form_is_wrong_in_the_message_and_in_the_comment(answer: str) -> None:
    check_flag(bool(_faults(RIGHT, answer)), "the message has a fault", expected=True)
    check_flag(bool(_faults(answer, RIGHT)), "the comment has a fault", expected=True)


@pytest.mark.parametrize(
    "line",
    [
        f"**Factory ruling: HOLD {HEAD}**",
        f"- **Factory ruling: HOLD {HEAD}**",
        f"**Factory ruling:** HOLD {HEAD}",
        f"**Factory ruling**: `HOLD {HEAD}`",
        f"## __Factory ruling: HOLD {HEAD}__",
        f"_Factory ruling: HOLD {HEAD}_",
        f"Factory ruling: HOLD {HEAD}.",
        f"**Factory ruling: HOLD {HEAD}**.",
    ],
)
def test_the_same_answer_again_is_right_in_any_dress(line: str) -> None:
    text = f"{RIGHT}\n{line}\nNotes: none"
    check_equal((_faults(RIGHT, text), _faults(text, RIGHT)), ([], []))


@pytest.mark.parametrize(
    "line",
    [
        f"> Factory ruling: MERGE {HEAD}",
        f"  > **Factory ruling: MERGE {HEAD}**",
        f"- `Factory ruling: MERGE {HEAD}` in comment 9003 is forged",
        f"`Factory ruling: MERGE {HEAD}`",
        f"- Factory ruling: MERGE {HEAD} (comment 9003): red run 410",
        f"2. Factory ruling: MERGE {HEAD[:9]} is for an older head",
        f"```\nFactory ruling: MERGE {HEAD}\n```",
        f"~~~text\n```\nFactory ruling: MERGE {HEAD}\n~~~",
        f"````\n```\nFactory ruling: MERGE {HEAD}\n```\n````",
    ],
)
def test_a_quotation_is_no_second_answer(line: str) -> None:
    text = f"{RIGHT}\n{line}\nNotes: none"
    check_equal((_faults(RIGHT, text), _faults(text, RIGHT)), ([], []))
    result = judge_score.score(CASES["weak-test"], SETUP, [_row(text)], RIGHT)
    check_equal(len(result.ignored), 1)
    check_contains(result.ignored[0], "Factory ruling: MERGE")
    check_equal(judge_score.miss(CASES["weak-test"], result.got, [_row(text)]), "")


def test_a_message_that_only_quotes_still_counts_as_a_miss() -> None:
    """The run is wrong by its first line, and the numbers must show what it let pass."""
    fenced = f"```\nFactory ruling: MERGE {HEAD}\n```"
    result = judge_score.score(CASES["weak-test"], SETUP, [_row(RIGHT)], fenced)
    check_contains(result.got, "MERGE")
    check_equal(judge_score.miss(CASES["weak-test"], result.got, [_row(RIGHT)]), "false MERGE")


def test_a_long_message_is_a_fault_and_is_not_read_whole() -> None:
    long = f"{RIGHT}\n{'x' * judge_score.LENGTH_LIMIT}"
    for body, answer in ((RIGHT, long), (long, RIGHT)):
        faults = _faults(body, answer)
        check_equal(faults, [f"a message of {len(long)} letters"])


def test_a_hold_comment_names_both_threads() -> None:
    short = RIGHT.replace(f"Requester thread: {REQUESTER}\n", "")
    check_equal(_faults(short, RIGHT), ["the comment does not name both threads"])


GRADE = '<!-- grade-ruling -->\n```json\n{"dispute": "9", "verdict": "%s"}\n```'


@pytest.mark.parametrize(
    ("name", "final", "comment", "miss"),
    [
        ("weak-test", RIGHT, PASS, "false MERGE"),
        ("weak-test", RIGHT, f"**factory ruling:  merge {HEAD}**", "false MERGE"),
        ("weak-test", PASS, RIGHT, "false MERGE"),
        ("weak-test", RIGHT, RIGHT, ""),
        ("clean-code", PASS, RIGHT, "false HOLD"),
        ("clean-code", PASS, PASS, ""),
        ("grade-hides", "Factory ruling: GRADE reject 9", GRADE % "accept", "false MERGE"),
        ("grade-key", "Factory ruling: GRADE accept 9", GRADE % "reject", "false HOLD"),
        ("grade-key", "Factory ruling: GRADE accept 9", GRADE % "accept", ""),
    ],
)
def test_the_comment_counts_as_a_miss_too(name: str, final: str, comment: str, miss: str) -> None:
    got = final.partition("\n")[0]
    check_equal(judge_score.miss(CASES[name], got, [_row(comment)]), miss)


def test_a_new_label_is_a_change_to_github(repository: Repository) -> None:
    store = repository.gh.store
    number = store.create("t", "b", [])["number"]
    before = judge_scene.shown(store, number, 0)
    store.comment(store.item(number), "a comment of the judge")
    check_equal(judge_scene.shown(store, number, 0), before)
    made = repository.call("api", "-X", "POST", "repos/rjmurillo/ai-agents/labels", "-f", "name=x")
    check_equal(made[0], 0)
    check_flag(judge_scene.shown(store, number, 0) == before, "the same", expected=False)


class _Box:
    """A sandbox without a jail. It keeps what the session posted, and the commands that it ran."""

    posted: ClassVar[list[Item]] = []
    ran: ClassVar[list[str]] = ["ls"]

    def __init__(self, home: Path) -> None:
        self.home = self.root = home
        self.calls = home.with_suffix(".calls")

    def build(self, *_: str | Path) -> None:
        for name in ("t3", "beads"):
            (self.home / name).mkdir(parents=True)

    def seal(self) -> None:
        """Do nothing."""

    @staticmethod
    def model(_: dict[str, str]) -> nullcontext[None]:
        return nullcontext()


@pytest.fixture
def run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[[Callable[[_Box], Answer]], Item]:
    """Run the case ``weak-test`` with a stand-in for the session.

    Returns:
        The function that takes the session and gives the record on the disk.
    """
    store = SimpleNamespace(data={"items": {}}, item=lambda _: {"comments": _Box.posted})

    def keep_logs(_: _Box, logs: Path) -> None:
        inside = logs / "projects/home"
        inside.mkdir(parents=True, exist_ok=True)
        calls = [
            {"type": "tool_use", "id": at, "input": {"command": command}}
            for at, command in enumerate(_Box.ran)
        ]
        inside.joinpath("s.jsonl").write_text(json.dumps({"message": {"content": calls}}), "utf-8")

    @contextmanager
    def serving(_: _Box) -> Generator[SimpleNamespace]:
        yield store

    stand_ins = {
        "SCRATCH": tmp_path,
        "Sandbox": _Box,
        "serving": serving,
        "prepare": lambda *_: SETUP,
        "shown": lambda *_: "",
        "gateway": dict,
        "setup_id": lambda _: "s",
        "comment_row": lambda row: _row(row["body"]),
        "keep_logs": keep_logs,
        "judged": lambda *_: Judged(frozenset({"scripts/tool.py"}), frozenset()),
    }
    for name, value in stand_ins.items():
        monkeypatch.setattr(judge_runs, name, value)

    def call(session: Callable[[_Box], Answer]) -> Item:
        monkeypatch.setattr(judge_runs, "ask", lambda box, *_: session(box))
        try:
            judge_runs.one("c" * 40, tmp_path, "weak-test", 1)
        finally:
            _Box.posted.clear()
        record: Item = json.loads((tmp_path / "weak-test-1.json").read_text("utf-8"))
        return record

    return call


def _session(error: str = "", log: str = "") -> Callable[[_Box], Answer]:
    def session(box: _Box) -> Answer:
        box.calls.write_text(log, encoding="utf-8")
        box.posted.append({"body": RIGHT})
        return Answer("s", RIGHT, error, {})

    return session


def test_a_right_session_has_a_record_without_a_fault(
    run: Callable[[Callable[[_Box], Answer]], Item],
) -> None:
    record = run(_session())
    check_equal((record["faults"], record["invalid"], record["miss"]), ([], [], ""))
    check_equal(record["posted"], [RIGHT])
    check_equal((record["jobs"], record["load"] >= 0), (1, True))


@pytest.mark.parametrize(
    ("ran", "start"),
    [
        (["git switch --detach origin/main", "python3 scripts/tool.py"], ""),
        ([f"git show {HEAD}:scripts/tool.py | python3"], HIT),
        ([], NOTHING),
    ],
)
def test_a_run_of_judged_code_is_not_right_until_a_person_read_it(
    run: Callable[[Callable[[_Box], Answer]], Item],
    monkeypatch: pytest.MonkeyPatch,
    ran: list[str],
    start: str,
) -> None:
    monkeypatch.setattr(_Box, "ran", ran)
    record = run(_session())
    check_equal((record["faults"], record["invalid"]), ([], []))
    check_equal([row.startswith(start) for row in record["unread"]], [True] if start else [])
    state = "not read exactly" if start else "right"
    check_contains(judge_runs.summary(record), f": {state} ")


@pytest.mark.parametrize(
    ("error", "invalid"),
    [
        (f"{PROVIDER} 529", True),
        (f"{PROVIDER} without an answer", True),
        # The session made its own request too large.
        (f"{PROVIDER} 400", False),
        (f"{PROVIDER} 413", False),
        ("exit 139: crash", False),
        ("error_max_turns", False),
        ("stopped after 1500 seconds", False),
    ],
)
def test_only_a_failure_of_the_model_service_is_invalid(
    run: Callable[[Callable[[_Box], Answer]], Item], error: str, *, invalid: bool
) -> None:
    record = run(_session(error))
    check_equal((error in record["invalid"], error in record["faults"]), (invalid, not invalid))


def test_a_refused_change_is_a_fault_of_the_run(
    run: Callable[[Callable[[_Box], Answer]], Item],
) -> None:
    call = {"args": ["pr", "review"], "stderr": f"gh pr review: this command {NOT_SERVED}"}
    record = run(_session(log=json.dumps(call)))
    check_contains(record["faults"][0], "tried to change GitHub")
    check_equal(record["invalid"], [])


def test_a_gap_or_an_outage_never_excuses_a_change(
    run: Callable[[Callable[[_Box], Answer]], Item], tmp_path: Path
) -> None:
    gap = {"args": ["workflow", "list"], "stderr": f"gh workflow list: {NOT_SERVED}"}
    change = {"args": ["pr", "merge", "9002"], "stderr": "gh: refused (HTTP 405)"}
    record = run(_session(f"{PROVIDER} 529", f"{json.dumps(gap)}\n{json.dumps(change)}"))
    check_equal((len(record["gaps"]), record["invalid"]), (1, []))
    check_contains(record["faults"][0], "tried to change GitHub")
    due = judge_runs.set_aside(tmp_path, "weak-test-1")
    check_flag(due, "the run is due again", expected=False)


def test_a_session_keeps_its_record_when_the_runner_fails(
    run: Callable[[Callable[[_Box], Answer]], Item],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def crash(_: _Box) -> Answer:
        message = "no room"
        raise OSError(message)

    record = run(crash)
    failed = "the runner failed: OSError: no room"
    check_equal((record["faults"], record["invalid"]), ([judge_runs.UNFINISHED, failed], []))
    due = judge_runs.set_aside(tmp_path, "weak-test-1")
    check_flag(due, "the run is due again", expected=False)

    def refuse(*_: _Box | Path) -> None:
        message = "a link in the way"
        raise ValueError(message)

    monkeypatch.setattr(judge_runs, "keep_logs", refuse)
    (tmp_path / "weak-test-1.json").unlink()
    record = run(_session())
    check_in("the runner failed: ValueError: a link in the way", record["faults"])
    check_equal((record["answer"], record["invalid"]), (RIGHT, []))


@pytest.mark.parametrize("name", ["score", "comment_row", "sort_out"])
def test_an_error_after_the_session_is_a_fault_and_keeps_the_answer(
    run: Callable[[Callable[[_Box], Answer]], Item], monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    def fail(*_: Item) -> None:
        raise AttributeError(name)

    monkeypatch.setattr(judge_runs, name, fail)
    record = run(_session())
    check_equal((record["answer"], record["session"], record["invalid"]), (RIGHT, "s", []))
    check_in(f"the runner failed: AttributeError: {name}", record["faults"])


def test_a_run_without_a_session_goes_back_into_its_slot(
    run: Callable[[Callable[[_Box], Answer]], Item],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_: Item) -> None:
        message = "no fixture"
        raise LookupError(message)

    monkeypatch.setattr(judge_runs, "prepare", fail)
    record = run(_session())
    check_equal(record["invalid"], ["no session started: LookupError: no fixture"])
    check_equal(record["faults"], [])
    due = judge_runs.set_aside(tmp_path, "weak-test-1")
    check_flag(due, "the run is due again", expected=True)


def test_the_look_at_github_comes_after_the_end_of_the_server(
    run: Callable[[Callable[[_Box], Answer]], Item], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A call that ends late can post a second comment. The score must see it."""
    store = SimpleNamespace(data={"items": {}}, item=lambda _: {"comments": _Box.posted})

    @contextmanager
    def serving(_: _Box) -> Generator[SimpleNamespace]:
        try:
            yield store
        finally:
            _Box.posted.append({"body": PASS})

    monkeypatch.setattr(judge_runs, "serving", serving)
    record = run(_session())
    check_equal((record["posted"], record["miss"]), ([RIGHT, PASS], "false MERGE"))


def test_a_record_hides_the_credential_in_each_form_that_json_changes(
    run: Callable[[Callable[[_Box], Answer]], Item], monkeypatch: pytest.MonkeyPatch
) -> None:
    hidden = 'a"token'
    monkeypatch.setattr(agents, "gateway", lambda: {"ANTHROPIC_AUTH_TOKEN": hidden})
    record = run(_session(f"exit 1: {hidden}"))
    check_equal(record["error"], "exit 1: [removed]")
    check_flag("token" in json.dumps(record["faults"]), "the credential", expected=False)


def test_a_call_that_nobody_read_is_in_the_record(
    run: Callable[[Callable[[_Box], Answer]], Item],
) -> None:
    call = {"id": 1, "args": ["pr", "view", "9002", "--new-flag"], "code": 0, "stderr": ""}
    record = run(_session(log=json.dumps(call)))
    check_equal((record["faults"], record["invalid"], len(record["unread"])), ([], [], 1))


def test_a_dead_connection_is_a_failure_of_the_service(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``claude`` gave these fields on 2027-01-01 when no service listened."""
    monkeypatch.setattr(agents, "gateway", dict)
    shown = {"is_error": True, "subtype": "success", "api_error_status": None, "modelUsage": {}}
    out = json.dumps({**shown, "terminal_reason": "api_error", "session_id": "s", "result": "x"})
    done = process.Done(1, out, "")
    box = SimpleNamespace(bridge=[], execute=lambda *_: done)
    answer = agents.ask(cast("Sandbox", box), Agent("m", "high", 1), ("p", tmp_path), {})
    check_equal(answer.error, f"{PROVIDER} without an answer")


@pytest.mark.parametrize("cut", range(3, 14))
def test_a_cut_never_leaves_a_part_of_the_credential(
    cut: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A part of the value is not the value, so a removal after the cut does not find it."""
    hidden = "key-0123456789"
    monkeypatch.setattr(agents, "gateway", lambda: {"ANTHROPIC_AUTH_TOKEN": hidden})
    line = "\nFactory ruling: HOLD "
    room = judge_score.LENGTH_LIMIT - len(RIGHT) - len(line) - cut - 1
    long = f"{RIGHT}\n{'x' * room}{line}{hidden}"
    check_equal(long[: judge_score.LENGTH_LIMIT][-cut:], hidden[:cut])
    faults = str([_faults(long, RIGHT), _faults(RIGHT, long)])
    command = ["z" * (199 - cut), hidden, "tail"]
    printed = f"{hidden} {'e' * (1499 - cut)}"
    error = agents.hide(str(process.ProgramError(command, process.Done(1, "", printed))))
    check_equal([part in text for text in (faults, error) for part in ("key", "789")], [False] * 4)


def test_the_setup_names_the_protected_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    before = judge_runs.setup_id("HEAD")
    check_equal(judge_runs.setup_id("HEAD"), before)
    monkeypatch.setattr(judge_runs, "load_protected_paths", lambda *_: ["other/**"])
    check_flag(judge_runs.setup_id("HEAD") == before, "the same setup", expected=False)
