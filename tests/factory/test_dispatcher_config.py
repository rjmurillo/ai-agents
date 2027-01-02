"""Tests for the version pin of the dispatcher config."""

from __future__ import annotations

import inspect
import json
import re
from functools import partial
from typing import TYPE_CHECKING

import pytest

from scripts.factory import dispatcher_state as ds
from scripts.factory.loop_core import LoopError
from scripts.factory.model_frontier_report import unknown
from scripts.factory.model_frontier_rows import spend
from scripts.factory.model_frontier_switch import Switch
from tests.factory.dispatcher_state_helpers import (
    DISPATCHER,
    NOW,
    ROOT,
    Repo,
    pinned,
    record_example,
    run,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from scripts.factory.loop_core import Json

RULES = ".project-toolkit/factory/dispatcher/dispatcher.md"
SCHEMA_FILE = ".project-toolkit/factory/dispatcher/state.schema.json"
A, B = "a" * 40, "b" * 40


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path / "repo")


# --- config version ---------------------------------------------------------


def test_version_is_the_last_commit_that_changed_the_rules(repo: Repo) -> None:
    rules = repo.commit(RULES, "one")
    head = repo.commit("other.py", "x")
    expect_equal(ds.config_version(repo.path, "HEAD"), (head, rules))


def test_a_schema_edit_is_not_a_config_change(repo: Repo) -> None:
    rules = repo.commit(RULES, "one")
    repo.commit(SCHEMA_FILE, "{}")
    expect_equal(ds.config_version(repo.path, "HEAD")[1], rules)


def test_a_side_branch_change_counts_from_its_merge(repo: Repo) -> None:
    repo.commit(RULES, "one")
    repo.git("checkout", "-q", "-b", "side")
    side = repo.commit(RULES, "two")
    repo.git("checkout", "-q", "main")
    repo.commit("other.py", "x")
    repo.git("merge", "-q", "--no-ff", "-m", "merge", "side")
    merge = repo.git("rev-parse", "HEAD")
    expect_equal(ds.config_version(repo.path, "HEAD"), (merge, merge))
    expect(merge != side, "the merge made no commit")


def test_a_revert_is_a_new_version(repo: Repo) -> None:
    first = repo.commit(RULES, "one")
    repo.commit(RULES, "two")
    back = repo.commit(RULES, "one")
    expect_equal(ds.config_version(repo.path, "HEAD")[1], back)
    expect(back != first, "the commit that restores the rules is not a new commit")


@pytest.mark.parametrize("name", ["nope", "--all", ""])
def test_an_unknown_commit_names_the_fix(repo: Repo, name: str) -> None:
    repo.commit(RULES, "one")
    with pytest.raises(LoopError, match="git fetch origin main") as error:
        ds.config_version(repo.path, name)
    expect_equal(error.value.code, 2)


def test_a_commit_with_no_config_is_refused(repo: Repo) -> None:
    repo.commit("other.py", "x")
    with pytest.raises(LoopError, match="holds no dispatcher config"):
        ds.config_version(repo.path, "HEAD")


def test_a_shallow_clone_is_refused(repo: Repo, tmp_path: Path) -> None:
    repo.commit(RULES, "one")
    repo.commit("other.py", "x")
    repo.git("clone", "-q", "--depth", "1", repo.path.as_uri(), str(tmp_path / "shallow"))
    with pytest.raises(LoopError, match="--unshallow") as error:
        ds.config_version(tmp_path / "shallow", "HEAD")
    expect_equal(error.value.code, 2)


def test_a_folder_with_no_repository_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(LoopError, match="git rev-parse failed") as error:
        ds.config_version(tmp_path, "HEAD")
    expect_equal(error.value.code, 2)


def test_each_config_path_exists_and_covers_the_linked_rules() -> None:
    expect_equal([path for path in ds.CONFIG_PATHS if not (ROOT / path).exists()], [])
    charter = (ROOT / ds.FACTORY / "director.md").read_text(encoding="utf-8")
    section = charter.split("## Definition and authority", 1)[1].split("\n## ", 1)[0]
    named = set(re.findall(r"\]\(([^)#]+)", section)) | set(re.findall(r"`(router/\S+)`", section))
    rules = (DISPATCHER / "dispatcher.md").read_text(encoding="utf-8")
    linked = set(re.findall(r"\]\(\.\./((?!\.\.)[^)#]+)", rules))
    expect(named, "director.md names no file")
    expect(linked, "dispatcher.md links no file")
    named |= linked
    for name in named:
        path = f"{ds.FACTORY}/{name}"
        expect(any(path == item or path.startswith(f"{item}/") for item in ds.CONFIG_PATHS), name)
    programs = {
        f"scripts/factory/{path.name}" for path in ROOT.glob("scripts/factory/dispatch_*.py")
    }
    expect_equal(programs - set(ds.CONFIG_PATHS), set())


@pytest.mark.parametrize("rule", [Switch, spend, unknown])
def test_each_part_of_the_switch_rule_is_in_the_config_version(rule: Callable[..., object]) -> None:
    source = inspect.getsourcefile(rule) or ""
    expect(any(source == str(ROOT / path) for path in ds.CONFIG_PATHS), source)


# --- pin --------------------------------------------------------------------


def test_the_first_pin_records_no_change() -> None:
    state = record_example()
    result = ds.pin(state, "1", lambda: (A, A), NOW)
    expect_equal(state["config"], pinned(A))
    expect_equal((result["resumed"], result["changed"]), (False, False))
    expect_equal(state["config_changes"], [])


def test_a_resumed_cycle_keeps_its_pin_and_reads_no_git() -> None:
    state = {**record_example(), "config": pinned(A)}

    def fail() -> tuple[str, str]:
        raise AssertionError

    result = ds.pin(state, "1", fail, "later")
    expect_equal(result, {**pinned(A), "resumed": True, "changed": False})
    expect_equal(state["config"], pinned(A))


def test_a_new_cycle_after_a_crash_records_the_change_once() -> None:
    state = {
        **record_example(),
        "config": pinned(A),
        "last_cycle": {"run": "2", "finished_at": None},
        "active_workers": [{"issue": 9}, {"issue": 3}],
        "pending_launch": {"issue": 5},
    }
    expect(ds.pin(state, "2", lambda: (B, B), NOW)["changed"], "the pin reports no change")
    ds.pin(state, "2", lambda: (A, A), NOW)
    ds.pin(state, "3", lambda: (B, B), NOW)
    row = {"cycle": "2", "at": NOW, "from": A, "to": B, "issues": [3, 5, 9]}
    expect_equal(state["config_changes"], [row])
    expect_equal(state["config"]["cycle"], "3")


@pytest.mark.parametrize(
    "workers",
    [[{"thread_id": "t"}], ["x"], {"7": {}}, {"issue": 7}, [{"issue": True}], None],
)
def test_a_change_with_an_unnamed_issue_is_refused(workers: Json) -> None:
    state = {**record_example(), "config": pinned(A), "active_workers": workers}
    with pytest.raises(LoopError, match="names no issue number") as error:
        ds.pin(state, "2", lambda: (B, B), NOW)
    expect_equal(error.value.code, 1)


def test_only_the_newest_changes_stay() -> None:
    state = {**record_example(), "config": pinned(A)}
    for number in range(2, 25):
        ds.pin(state, str(number), partial(lambda v: (v, v), (A, B)[number % 2]), NOW)
    cycles = [row["cycle"] for row in state["config_changes"]]
    expect_equal(cycles, [str(number) for number in range(5, 25)])


@pytest.mark.parametrize("cycle", ["", "  "])
def test_a_blank_cycle_is_refused(
    cycle: str, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = state_file.read_bytes()
    code, out, _ = run(capsys, "pin", "--state-file", state_file, "--cycle", cycle)
    expect_equal(code, 2)
    expect("--cycle is empty" in out["error"], repr(out["error"]))
    expect_equal(state_file.read_bytes(), before)


@pytest.mark.parametrize(
    "bad",
    [
        {"config": "x"},
        {"config": {**pinned(A), "commit": "main"}},
        {"config": {**pinned(A), "commit": f"{A}\n"}},
        {"config": {**pinned(A), "version": f"{A}\n"}},
        {"config_changes": {}},
    ],
)
def test_a_broken_pin_field_is_refused(bad: dict) -> None:
    for cycle in ("1", "2") if "config" in bad else ("2",):
        with pytest.raises(LoopError, match="Run the check command"):
            ds.pin({**record_example(), **bad}, cycle, lambda: (B, B), NOW)


def test_a_broken_change_list_does_not_unpin_a_resumed_cycle() -> None:
    state = {**record_example(), "config": pinned(A), "config_changes": None}
    expect_equal(ds.pin(state, "1", lambda: (B, B), NOW)["commit"], A)


def test_pin_command_writes_the_file_and_keeps_the_rest(
    repo: Repo, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = json.loads(state_file.read_text(encoding="utf-8"))
    rules = repo.commit(RULES, "one")
    base = ("pin", "--state-file", state_file, "--commit", "HEAD", "--repo", repo.path)
    code, out, _ = run(capsys, *base, "--cycle", "run-1")
    after = json.loads(state_file.read_text(encoding="utf-8"))
    expect_equal(code, 0)
    expect_equal((out["version"], after["config"]["version"]), (rules, rules))
    expect_equal({**after, "config": None}, {"config_changes": [], **before, "config": None})


def test_pin_dry_run_and_failure_leave_the_file_alone(
    repo: Repo, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = state_file.read_bytes()
    repo.commit(RULES, "one")
    base = ("pin", "--state-file", state_file, "--repo", repo.path, "--cycle", "1")
    expect_equal(run(capsys, *base, "--commit", "HEAD", "--dry-run")[0], 0)
    code, out, err = run(capsys, *base, "--commit", "nope")
    expect_equal(code, 2)
    expect(out["error"] in err, repr(err))
    expect_equal(state_file.read_bytes(), before)
