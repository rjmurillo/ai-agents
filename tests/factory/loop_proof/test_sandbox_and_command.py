"""The jail mounts nothing private, and the command keeps one record for each run."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_proof import __main__ as command
from scripts.factory.loop_proof import agents, process, scenarios
from scripts.factory.loop_proof.sandbox import CONFIG_DIR, HOST_HOME, JAIL_HOME, TOOLS, Sandbox
from tests.factory.factory_helpers import check_contains, check_equal, check_flag

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_proof.chain import Chain
    from scripts.factory.loop_proof.fake_github.store import Value
    from tests.factory.loop_proof.conftest import Repository


def test_the_jail_replaces_the_home_and_shows_only_the_tools(tmp_path: Path) -> None:
    argv = Sandbox(tmp_path / "run", tmp_path / "cache").argv(["true"], JAIL_HOME)
    hidden = argv.index("/home")
    check_equal(argv[hidden - 1], "--tmpfs")
    shown = [
        source
        for flag, source in zip(argv[hidden:], argv[hidden + 1 :], strict=False)
        if flag in {"--bind", "--ro-bind"} and source.startswith(f"{HOST_HOME}/")
    ]
    ours = {str(HOST_HOME / tool) for tool in TOOLS}
    private = [s for s in shown if s not in ours and not s.startswith(str(tmp_path))]
    check_equal(private, [str(HOST_HOME / ".cache/ai-agents/factory-heavy-turn.lock")])


def test_the_origin_refuses_a_push_to_main_and_hides_the_harness(
    repository: Repository, tmp_path: Path
) -> None:
    repository.commit({"scripts/factory/loop_proof/answer.py": "x\n"}, "test: harness")
    box = Sandbox(tmp_path / "run", tmp_path / "cache")
    box.build(repository.tree, "HEAD", {"docs/seed.md": "seed\n"})
    git = ["git", "--git-dir", str(box.origin)]
    check_equal(
        process.check([*git, "ls-tree", "-r", "--name-only", "main"]).split(),
        ["docs/seed.md", "page.md"],
    )
    tree = str(box.root / "work/tree")
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    process.check(["git", "-C", tree, *identity, "commit", "-q", "--allow-empty", "-m", "x"])
    push = ["git", "-C", tree, "push", str(box.origin)]
    refused = process.run([*push, "HEAD:refs/heads/main"], process.Setup())
    check_flag(refused.code == 0, "push to main", expected=False)
    check_contains(refused.err, "GH013")
    check_equal(process.run([*push, "HEAD:refs/heads/fix"], process.Setup()).code, 0)


def test_a_program_past_its_limit_is_stopped() -> None:
    done = process.run([sys.executable, "-c", "input()"], process.Setup(seconds=0.2))
    check_equal(done.code, None)


def test_a_failed_program_names_its_command() -> None:
    with pytest.raises(process.ProgramError, match="exit"):
        process.check([sys.executable, "-c", "raise SystemExit('exit now')"])


class Answers:
    """A jail whose agent ends in a fixed way."""

    def __init__(self, done: process.Done) -> None:
        self.done = done

    def execute(self, *_: Value) -> process.Done:
        return self.done


GOOD = {"is_error": False, "session_id": "s", "result": "3 open", "modelUsage": {}}


@pytest.mark.parametrize(
    ("done", "error"),
    [
        (process.Done(0, json.dumps(GOOD), ""), ""),
        (process.Done(1, json.dumps({**GOOD, "is_error": True, "subtype": "max"}), ""), "max"),
        (process.Done(1, "", "no login"), "exit 1: no login"),
        (process.Done(None, "", ""), "stopped after 900 seconds"),
    ],
)
def test_an_agent_that_did_not_end_well_has_an_error(
    done: process.Done, error: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(agents, "gateway", dict)
    answer = agents.ask(Answers(done), agents.WORKER, ("task", JAIL_HOME), {})  # type: ignore[arg-type]
    check_equal(answer.error, error)


@pytest.fixture
def quiet(repository: Repository, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Run the command over a small repository, with an agent chain that does nothing.

    Returns:
        The folder of the counted records.
    """
    docs = repository.tree / "proof"
    repository.commit({"proof/registration.json": '{"repeats": {"rare-noise": 2}}'}, "test: plan")

    def nothing(chain: Chain, _: Path) -> None:
        chain.box.host_path(CONFIG_DIR).joinpath("projects").mkdir()
        chain.note("queue before the cycle", code=0, out='{"ready": [{"issue": 9004}]}')

    monkeypatch.setattr(command, "ROOT", repository.tree)
    monkeypatch.setattr(command, "DOCS", docs)
    monkeypatch.setattr(command, "SCRATCH", tmp_path / "scratch")
    monkeypatch.setattr(command, "run", nothing)
    monkeypatch.setattr("scripts.factory.loop_proof.evidence.Reader._commits", lambda _: ())
    monkeypatch.setattr(agents, "gateway", dict)
    return docs / "runs"


def test_each_run_has_a_record_and_leaves_no_files(quiet: Path, tmp_path: Path) -> None:
    # The noise did not occur, so the runs fail. They are still kept.
    check_equal(command.main(["run"]), 1)
    check_equal(command.main(["run", "--repeats", "1"]), 1)
    check_equal(
        sorted(p.name for p in quiet.iterdir()), [f"rare-noise-{n}.json" for n in (1, 2, 3)]
    )
    check_equal(list((tmp_path / "scratch").iterdir()), [])


def test_the_report_fails_on_a_failed_run(quiet: Path, capsys: pytest.CaptureFixture[str]) -> None:
    check_flag(quiet.exists(), "records", expected=False)
    command.main(["run"])
    check_equal(command.main(["report"]), 1)
    check_contains(
        capsys.readouterr().out, "0 of 2 passed", "the noise occurred, no finding was ready"
    )


def test_a_counted_run_needs_a_committed_harness(quiet: Path, repository: Repository) -> None:
    (repository.tree / "page.md").write_text("changed\n", encoding="utf-8")
    check_equal(command.main(["run"]), 2)
    check_flag(quiet.exists(), "records", expected=False)


def test_an_unknown_case_is_refused(quiet: Path) -> None:
    check_equal(command.main(["run", "--scenario", "x"]), 2)
    check_flag(quiet.exists(), "records", expected=False)


def test_the_registration_covers_every_case() -> None:
    check_equal(set(command.registration()), set(scenarios.SCENARIOS))
