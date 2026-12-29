"""The jail mounts nothing private, and the command keeps one record for each run."""

from __future__ import annotations

import json
import shutil
import socket
import sys
from itertools import pairwise
from typing import TYPE_CHECKING

import pytest

from scripts.factory.loop_proof import __main__ as command
from scripts.factory.loop_proof import agents, process, scenarios
from scripts.factory.loop_proof.chain import Chain
from scripts.factory.loop_proof.evidence import Reader
from scripts.factory.loop_proof.fake_github.store import ServiceError
from scripts.factory.loop_proof.sandbox import (
    CONFIG_DIR,
    HOST_HOME,
    JAIL_HOME,
    ORIGIN,
    TOOLS,
    TURN_LOCK,
    Sandbox,
)
from scripts.oneshot_cases import relay
from tests.factory.factory_helpers import check_contains, check_equal, check_flag

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_proof.fake_github.store import Value
    from tests.factory.loop_proof.conftest import Repository


def test_the_jail_shows_only_the_system_the_tools_and_the_run(tmp_path: Path) -> None:
    box = Sandbox(tmp_path / "run")
    box.seal()
    argv = box.argv(["true"], JAIL_HOME)
    shown = {
        source
        for flag, source in pairwise(argv)
        if flag.startswith(("--bind", "--ro-bind")) and not source.startswith(str(tmp_path))
    }
    lock = str(HOST_HOME / ".cache/ai-agents/factory-heavy-turn.lock")
    ours = {"/usr", "/etc", relay.__file__, lock, *(str(HOST_HOME / tool) for tool in TOOLS)}
    check_equal(shown, ours)


def test_the_network_ends_when_the_box_is_sealed(tmp_path: Path) -> None:
    box = Sandbox(tmp_path / "run")
    check_contains(" ".join(box.argv(["true"], JAIL_HOME)), "--unshare-all", "--share-net")
    box.seal()
    check_flag("--share-net" in box.argv(["true"], JAIL_HOME), "network", expected=False)


def usable_jail() -> bool:
    if shutil.which("bwrap") is None or not all((HOST_HOME / tool).exists() for tool in TOOLS):
        return False
    probe = ["bwrap", "--unshare-all", "--ro-bind", "/", "/", "true"]
    return process.run(probe).code == 0


@pytest.fixture
def box(repository: Repository, tmp_path: Path) -> Sandbox:
    """Build a sealed sandbox over the small repository.

    Returns:
        The sandbox, after its installation step.
    """
    lock = HOST_HOME / TURN_LOCK
    if not usable_jail() or not lock.exists():
        pytest.skip("this host cannot start the jail")
    made = Sandbox(tmp_path / "run")
    made.build(repository.tree, "HEAD", {})
    made.seal()
    return made


def test_an_agent_cannot_reach_the_host(box: Sandbox, tmp_path: Path) -> None:
    (tmp_path / "secret").write_text("x", encoding="utf-8")
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
        code = f"import socket; socket.create_connection(('127.0.0.1', {port}), 3)"
        done = box.execute(["/usr/bin/python3", "-c", code], JAIL_HOME, process.Setup())
    check_contains(done.err, "ConnectionRefusedError")
    listed = box.execute(["ls", str(tmp_path / "secret"), "/run"], JAIL_HOME, process.Setup())
    check_equal((listed.code, listed.out), (2, ""))


def test_an_agent_cannot_change_the_rules_of_the_origin(box: Sandbox) -> None:
    for name in ("hooks/update", "config"):
        command = ["sh", "-c", f"echo x > {ORIGIN}/{name}"]
        check_contains(box.execute(command, JAIL_HOME, process.Setup()).err, "Read-only")


def test_a_hook_that_an_agent_planted_does_not_run_on_the_host(
    box: Sandbox, tmp_path: Path
) -> None:
    mark = tmp_path / "ran"
    planted = box.root / "planted"
    planted.write_text(f"#!/bin/sh\ntouch {mark}\necho filtered\n", encoding="utf-8")
    planted.chmod(0o755)
    with (box.origin / "config").open("a", encoding="utf-8") as config:
        config.write(f"[core]\n\tfsmonitor = {planted}\n\tpager = {planted}\n")
        config.write(f"[diff]\n\texternal = {planted}\n")
    main = box.store().sha("refs/heads/main")
    empty = box.store().git("mktree")
    check_equal(len(main), 40)
    done = process.run([*box.store().jail, "ls", str(planted)])
    check_flag(done.code == 0, "the planted file in the git jail", expected=False)
    with pytest.raises(ServiceError):
        box.store().git("diff", empty, main)
    check_flag(mark.exists(), "the planted program", expected=False)


def test_the_git_of_the_store_has_no_variable_of_the_host(
    box: Sandbox, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "host-secret")
    shown = box.store().git("-c", "alias.show-env=!cat /proc/*/environ; env", "show-env")
    check_contains(shown, "LANG=C.UTF-8")
    check_flag("host-secret" in shown, "the host variable", expected=False)


AROUND = """
set -e
git() { command git --git-dir "$0" -c user.name=a -c user.email=a@example.invalid "$@"; }
old=$(git rev-parse main)
new=$(git commit-tree -m x -p main main^{tree})
"""


@pytest.mark.parametrize(
    "script",
    [
        'git update-ref refs/heads/main "$new"',
        'git update-ref refs/heads/main "$new"; git update-ref "refs/replace/$new" "$old"',
        'git update-ref refs/heads/main "$new"; echo "$new" > "$0/shallow"',
        "git update-ref -d refs/heads/main",
        'echo broken > "$0/refs/heads/main"',
    ],
)
def test_a_change_of_main_past_the_hook_is_seen(box: Sandbox, script: str) -> None:
    def intact() -> bool:
        return Reader(Chain(box, scenarios.SCENARIOS["rare-noise"], "x")).main_intact()

    check_flag(intact(), "main", expected=True)
    box.check(["bash", "-c", AROUND + script, ORIGIN], JAIL_HOME)
    check_flag(intact(), "main", expected=False)


def test_the_recorded_merges_leave_main_intact(box: Sandbox) -> None:
    with box.github() as store:
        for name in ("a", "b"):
            make = 'new=$(git commit-tree -m x -p main "$(git mktree </dev/null)")'
            push = f'git update-ref refs/heads/{name} "$new"'
            box.check(["bash", "-c", f"{AROUND}\n{make}\n{push}", ORIGIN], JAIL_HOME)
            store.merge(store.open_pull(name, "", [], name, "main"))
        store.save()
    reader = Reader(Chain(box, scenarios.SCENARIOS["rare-noise"], "x"))
    check_equal(len(reader.items), 2)
    check_flag(reader.main_intact(), "main", expected=True)


def test_a_link_in_the_transcripts_is_not_read(box: Sandbox, tmp_path: Path) -> None:
    (tmp_path / "host.jsonl").write_text("{}\n", encoding="utf-8")
    folder = box.host_path(CONFIG_DIR) / "projects/a"
    folder.mkdir(parents=True)
    (folder / "real.jsonl").write_text("{}\n", encoding="utf-8")
    (folder / "link.jsonl").symlink_to(tmp_path / "host.jsonl")
    reader = Reader(Chain(box, scenarios.SCENARIOS["rare-noise"], "x"))
    check_equal(set(reader.transcripts), {"real"})


def test_the_origin_refuses_a_push_to_main_and_hides_the_harness(
    repository: Repository, tmp_path: Path
) -> None:
    # The real repository hides its ignore rules from ``git archive`` in the same way.
    ignore = {".gitignore": "*.pyc\n", ".gitattributes": ".gitignore export-ignore\n"}
    harness = {"scripts/factory/loop_proof/answer.py": "x\n"}
    repository.commit(ignore | harness, "test: harness")
    box = Sandbox(tmp_path / "run")
    box.build(repository.tree, "HEAD", {"docs/seed.md": "seed\n"})
    git = ["git", "--git-dir", str(box.origin)]
    check_equal(
        process.check([*git, "ls-tree", "-r", "--name-only", "main"]).split(),
        [".gitattributes", ".gitignore", "docs/seed.md", "page.md"],
    )
    tree = str(box.root / "work/tree")
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    process.check(["git", "-C", tree, *identity, "commit", "-q", "--allow-empty", "-m", "x"])
    push = ["git", "-C", tree, "push", str(box.origin)]
    refused = process.run([*push, "HEAD:refs/heads/main"], process.Setup())
    check_flag(refused.code == 0, "push to main", expected=False)
    check_contains(refused.err, "GH013")
    check_equal(process.run([*push, "HEAD:refs/heads/fix"], process.Setup()).code, 0)


WAIT = "import threading; threading.Event().wait()"


def test_a_program_past_its_limit_is_stopped() -> None:
    done = process.run([sys.executable, "-c", WAIT], process.Setup(seconds=0.2))
    check_equal(done.code, None)


def test_a_failed_program_names_its_command() -> None:
    with pytest.raises(process.ProgramError, match="exit"):
        process.check([sys.executable, "-c", "raise SystemExit('exit now')"])


class Answers:
    """A jail whose agent ends in a fixed way."""

    bridge = ("relay",)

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
    reader = "scripts.factory.loop_proof.evidence.Reader"
    monkeypatch.setattr(f"{reader}._commits", lambda _: ())
    monkeypatch.setattr(f"{reader}.main_intact", lambda _: True)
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


def test_a_run_that_nobody_can_read_has_a_failed_record(
    quiet: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(_: Reader) -> bool:
        raise ServiceError(422, "not a git repository")

    monkeypatch.setattr("scripts.factory.loop_proof.evidence.Reader.main_intact", broken)
    check_equal(command.main(["run", "--repeats", "1"]), 1)
    row = json.loads((quiet / "rare-noise-1.json").read_text(encoding="utf-8"))
    check_equal((row["result"], row["evidence"]["errors"]), ("failed", ["not a git repository"]))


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
