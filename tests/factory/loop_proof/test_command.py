"""The command of the loop proof: its records, its limits and its report."""

from __future__ import annotations

import json
import sys
from threading import Event, Thread
from time import sleep
from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_proof import __main__ as command
from scripts.factory.loop_proof import agents, process, scenarios, turns
from scripts.factory.loop_proof.chain import QUIET, Chain, LostWorkersError
from scripts.factory.loop_proof.fake_github.store import ServiceError
from scripts.factory.loop_proof.run_evidence import UNREADABLE, Reader
from scripts.factory.loop_proof.sandbox import (
    CONFIG_DIR,
    Sandbox,
)
from tests.build_scripts.orphan_test_helpers import symlink_or_skip
from tests.factory.factory_helpers import check_contains, check_equal, check_flag

if TYPE_CHECKING:
    from datetime import timedelta
    from pathlib import Path

    from scripts.factory.loop_proof.fake_github.store import Value
    from tests.factory.loop_proof.conftest import Repository


@pytest.fixture
def quiet(repository: Repository, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Run the command over a small repository, with an agent chain that does nothing.

    Returns:
        The folder of the counted records.
    """
    monkeypatch.setattr(turns, "calm", lambda: True)
    docs = repository.tree / "proof"
    plan = '{"rare-noise": {"runs": 2, "passes": 1}}'
    repository.commit({"proof/registration.json": plan}, "test: plan")

    def nothing(chain: Chain, _: Path) -> None:
        chain.box.host_path(CONFIG_DIR).joinpath("projects").mkdir()
        chain.note("installed")
        chain.note("queue before the cycle", code=0, out='{"ready": [{"issue": 9004}]}')

    monkeypatch.setattr(process, "_stopped", Event())
    monkeypatch.setattr(command, "ROOT", repository.tree)
    monkeypatch.setattr(command, "DOCS", docs)
    monkeypatch.setattr(command, "SCRATCH", tmp_path / "scratch")
    monkeypatch.setattr(command, "QUEUE", tmp_path / "queue.lock")
    monkeypatch.setattr(command, "PILOTS", tmp_path / "pilots")
    monkeypatch.setattr(command, "LOGS", tmp_path / "logs")
    monkeypatch.setattr(command, "run", nothing)
    for name in ("ROOM_ALONE", "ROOM_BESIDE"):
        monkeypatch.setattr(turns, name, 0)
    reader = "scripts.factory.loop_proof.run_evidence.Reader"
    monkeypatch.setattr(f"{reader}._commits", lambda _: ())
    monkeypatch.setattr(f"{reader}.main_intact", lambda _: True)
    monkeypatch.setattr(agents, "gateway", dict)
    return docs / "runs" / command.setup_id("HEAD")


def test_each_run_has_a_record_and_leaves_no_files(quiet: Path, tmp_path: Path) -> None:
    # The noise did not occur, so the runs fail. They are kept, and nothing replaces them.
    check_equal(command.main(["run"]), 1)
    check_equal(command.main(["run"]), 1)
    check_equal(sorted(p.name for p in quiet.iterdir()), [f"rare-noise-{n}.json" for n in (1, 2)])
    check_equal(list((tmp_path / "scratch").iterdir()), [])


def test_the_logs_outlive_the_sandbox(quiet: Path, tmp_path: Path) -> None:
    check_equal(command.main(["run"]), 1)
    row = json.loads((quiet / "rare-noise-1.json").read_text(encoding="utf-8"))
    folder = f"rare-noise-1-{row['started_at'].replace(':', '')}"
    kept = tmp_path / "logs" / row["commit"][:12] / folder / "steps.json"
    check_equal(json.loads(kept.read_text(encoding="utf-8"))[0]["step"], "installed")


def test_saved_logs_follow_no_link_and_a_second_copy_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "secret").write_text("x", encoding="utf-8")
    folder = tmp_path / "run/transcripts"
    folder.mkdir(parents=True)
    symlink_or_skip(folder / "a.jsonl", tmp_path / "secret")
    for _ in range(2):
        command.save_logs(tmp_path / "run", tmp_path / "kept")
    check_flag((tmp_path / "kept/transcripts/a.jsonl").is_symlink(), "link", expected=True)
    check_contains(capsys.readouterr().err, "kept: some logs were not saved")


def test_a_folder_too_deep_to_copy_stops_no_other_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    deep = tmp_path / "run/transcripts"
    deep.mkdir(parents=True)
    for _ in range(sys.getrecursionlimit()):
        deep /= "d"
        deep.mkdir()
    command.save_logs(tmp_path / "run", tmp_path / "kept")
    check_contains(capsys.readouterr().err, "kept: some logs were not saved")


def test_a_run_that_nobody_can_read_has_a_failed_record(
    quiet: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(_: Reader) -> bool:
        raise ServiceError(422, "not a git repository")

    monkeypatch.setattr("scripts.factory.loop_proof.run_evidence.Reader.main_intact", broken)
    check_equal(command.main(["run"]), 1)
    row = json.loads((quiet / "rare-noise-1.json").read_text(encoding="utf-8"))
    check_equal((row["result"], row["evidence"]["errors"]), ("failed", ["not a git repository"]))


def test_a_ledger_record_that_the_rule_cannot_read_fails(
    quiet: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad = {"cycle": 1, "outcome": "no-pr", "worked": 5}
    monkeypatch.setattr(Reader, "_records", lambda *_: (bad,))
    check_equal(command.main(["run", "--scenario", "rare-noise"]), 1)
    rows = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(quiet.iterdir())]
    check_equal([row["result"] for row in rows], ["failed", "failed"])


def test_a_record_keeps_a_broken_character_and_an_earlier_record_stays(
    quiet: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(chain: Chain, _: Path) -> None:
        chain.note("installed", said="cut \ud83d")

    monkeypatch.setattr(command, "run", broken)
    check_equal(command.main(["run"]), 1)
    kept = (quiet / "rare-noise-1.json").read_text(encoding="utf-8")
    check_equal(json.loads(kept)["run"], "rare-noise-1")
    with pytest.raises(FileExistsError):
        command.one(
            command.Plan(quiet, "HEAD", keep=False, turns=turns.Turns(1, quiet)), "rare-noise", 1
        )
    check_equal((quiet / "rare-noise-1.json").read_text(encoding="utf-8"), kept)


def test_a_first_write_that_fails_leaves_no_record(
    quiet: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse() -> dict[str, str]:
        raise KeyError

    monkeypatch.setattr(agents, "gateway", refuse)
    with pytest.raises(KeyError):
        command.main(["run"])
    check_equal(list(quiet.iterdir()), [])


@pytest.mark.parametrize(("outages", "cause"), [(3, "provider error"), (2, "error")])
def test_lost_workers_name_the_provider_only_when_it_stopped_too_many(
    outages: int, cause: str
) -> None:
    lost = ["provider error 529"] * outages + ["stopped after 900 seconds"]
    check_equal(str(LostWorkersError(lost, 18)).partition(" in ")[0], cause)


def test_the_next_run_works_while_the_first_one_waits(
    quiet: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    order: list[str] = []
    second = Event()

    def waiting(chain: Chain, _: Path) -> None:
        order.append(chain.name)
        chain.note("installed")
        if chain.name == "rare-noise-2":
            second.set()
            return
        monkeypatch.setattr(turns, "wait", lambda _: second.wait(30))
        chain.rest(QUIET)
        order.append("back")

    monkeypatch.setattr(command, "run", waiting)
    check_equal(command.main(["run", "--at-once", "1"]), 1)
    check_equal(order, ["rare-noise-1", "rare-noise-2", "back"])
    check_equal(len(list(quiet.iterdir())), 2)


def test_a_waiting_run_comes_back_after_another_run_crashed(
    quiet: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    second = Event()
    back = Event()

    def waiting(chain: Chain, _: Path) -> None:
        if chain.name == "rare-noise-2":
            second.set()
            raise LostWorkersError(["provider error 529"] * 3, 18)
        chain.note("installed")
        chain.rest(QUIET)
        back.set()

    def until_the_starter_saw_the_crash(_: timedelta) -> None:
        second.wait(30)
        sleep(0.5)

    monkeypatch.setattr(turns, "wait", until_the_starter_saw_the_crash)
    monkeypatch.setattr(command, "run", waiting)
    for folder in (quiet, tmp_path / "scratch"):
        folder.mkdir(parents=True)
    plan = command.Plan(quiet, "HEAD", keep=False, turns=turns.Turns(1, quiet))
    done = Thread(target=command.start, args=(plan, [("rare-noise", n) for n in (1, 2, 3)]))
    done.daemon = True
    done.start()
    hung = not back.wait(20)
    # A run that still waits here ends now, so a failure leaves no process.
    process.stop_all()
    done.join(20)
    check_flag(hung, "the first run waits without end", expected=False)
    check_equal(sorted(path.stem for path in quiet.iterdir()), ["rare-noise-1", "rare-noise-2"])


def test_a_pilot_keeps_its_records_outside_the_proof(quiet: Path, tmp_path: Path) -> None:
    for _ in range(2):
        check_equal(command.main(["run", "--pilot"]), 1)
    check_equal(len(list((tmp_path / "pilots").iterdir())), 2)
    check_flag(quiet.exists(), "counted records", expected=False)


def test_a_failed_build_is_a_crash_and_gets_a_limited_number_of_new_runs(
    quiet: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: Value) -> None:
        raise OSError

    monkeypatch.setattr(Sandbox, "build", refuse)
    for kept in range(1, 6):
        check_equal(command.main(["run"]), 1)
        # Two runs are missing. The first crash keeps the second one from the same outage.
        check_equal(len(list(quiet.iterdir())), min(kept, 4))
    results = [json.loads(p.read_text(encoding="utf-8"))["result"] for p in quiet.iterdir()]
    check_equal(results, ["crashed"] * 4)


def test_a_file_that_names_the_proof_is_a_crash_with_that_cause(
    quiet: Path, repository: Repository
) -> None:
    repository.commit({"docs/a.md": "see scripts/factory/loop_proof\n"}, "docs: a")
    check_equal(command.main(["run"]), 1)
    records = quiet.parent / command.setup_id("HEAD")
    # The leak is in the commit, so the second run would stop for the same reason.
    (row,) = [json.loads(path.read_text(encoding="utf-8")) for path in records.iterdir()]
    check_equal(row["result"], "crashed")
    check_contains(row["evidence"]["errors"][-1], "docs/a.md")


@pytest.mark.parametrize(("step", "result"), [("installed", "failed"), ("packages", "crashed")])
def test_an_interrupted_run_counts_when_the_jail_was_ready(
    quiet: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str, result: str
) -> None:
    def interrupted(chain: Chain, _: Path) -> None:
        chain.note(step)
        process.stop_all()

    monkeypatch.setattr(command, "run", interrupted)
    (tmp_path / "scratch").mkdir()
    quiet.mkdir(parents=True)
    plan = command.Plan(quiet, "HEAD", keep=False, turns=turns.Turns(1, quiet))
    check_equal(command.one(plan, "rare-noise", 1).result, result)


def test_a_run_that_the_host_ended_keeps_a_failed_record(
    quiet: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def lost(*_: Value) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(command, "run", lost)
    (tmp_path / "scratch").mkdir()
    quiet.mkdir(parents=True)
    with pytest.raises(KeyboardInterrupt):
        command.one(
            command.Plan(quiet, "HEAD", keep=False, turns=turns.Turns(1, quiet)), "rare-noise", 1
        )
    row = json.loads((quiet / "rare-noise-1.json").read_text(encoding="utf-8"))
    check_equal((row["result"], row["evidence"]["errors"]), ("failed", ["the run did not end"]))


def test_the_newest_setup_decides_and_a_registered_miss_is_allowed(
    quiet: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    facts = UNREADABLE._asdict()
    row = {"stage": "queue", "checks": {"a": True}, "evidence": facts}
    sets = {"old": ("1", ["failed", "failed"]), "new": ("2", ["passed", "crashed", "failed"])}
    for folder, (day, results) in sets.items():
        (quiet.parent / folder).mkdir(parents=True)
        for number, result in enumerate(results, 1):
            name = f"rare-noise-{number}"
            shown = json.dumps({**row, "run": name, "result": result, "started_at": day})
            (quiet.parent / folder / f"{name}.json").write_text(shown, encoding="utf-8")
    check_equal(command.main(["report"]), 0)
    check_contains(capsys.readouterr().out, "setup old", "the rule is 1 of 2: does not hold")


def test_the_setup_changes_with_the_code_but_not_with_a_record(
    quiet: Path, repository: Repository
) -> None:
    before = command.setup_id("HEAD")
    name = str(quiet.relative_to(repository.tree) / "rare-noise-1.json")
    repository.commit({name: "{}"}, "test: record")
    check_equal(command.setup_id("HEAD"), before)
    repository.commit({"page.md": "changed\n"}, "test: code")
    check_flag(command.setup_id("HEAD") == before, "the same setup", expected=False)


def test_the_report_fails_on_a_failed_run(quiet: Path, capsys: pytest.CaptureFixture[str]) -> None:
    check_flag(quiet.exists(), "records", expected=False)
    command.main(["run"])
    check_equal(command.main(["report"]), 1)
    check_contains(
        capsys.readouterr().out, "0 of 2 passed", "the judge filed a finding, no finding was ready"
    )


def test_a_counted_run_needs_a_committed_harness(quiet: Path, repository: Repository) -> None:
    (repository.tree / "page.md").write_text("changed\n", encoding="utf-8")
    check_equal(command.main(["run"]), 2)
    check_flag(quiet.exists(), "records", expected=False)


def test_an_unknown_case_is_refused(quiet: Path) -> None:
    check_equal(command.main(["run", "--scenario", "x"]), 2)
    check_equal(command.main(["run", "--repeats", "1"]), 2)
    check_flag(quiet.exists(), "records", expected=False)


def test_the_registration_covers_every_case() -> None:
    check_equal(set(command.registration()), set(scenarios.SCENARIOS))
