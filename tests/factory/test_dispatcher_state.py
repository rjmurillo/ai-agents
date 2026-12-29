"""Tests for the dispatcher config pin and the state record check."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from scripts.ci.merge_tree_materialization import run_git
from scripts.factory import dispatcher_state as ds
from scripts.factory.loop_core import LoopError
from scripts.friction_judge import attempts

ROOT = Path(__file__).resolve().parents[2]
DISPATCHER = ROOT / ".project-toolkit/factory/dispatcher"
RULES = ".project-toolkit/factory/dispatcher/dispatcher.md"
SCHEMA_FILE = ".project-toolkit/factory/dispatcher/state.schema.json"
A, B = "a" * 40, "b" * 40
NOW = "2026-12-29T12:00:00Z"


def readme_example() -> dict:
    text = (DISPATCHER / "README.md").read_text(encoding="utf-8")
    shape = text.split("Record shape (", 1)[1]
    return json.loads(re.search(r"```json\n(.*?)```", shape, re.DOTALL)[1])


def pinned(version: str) -> dict:
    return {"cycle": "1", "commit": version, "version": version, "pinned_at": NOW}


@pytest.fixture
def state_file(tmp_path: Path) -> Path:
    path = tmp_path / "state.json"
    path.write_text(json.dumps(readme_example(), indent=2), encoding="utf-8")
    return path


class Repo:
    """A Git repository with one definition file and one other file."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.git("config", "commit.gpgsign", "false")

    def git(self, *args: str) -> str:
        result = run_git(self.path, *args)
        assert result.returncode == 0, result.stderr
        return result.stdout.strip()

    def commit(self, name: str, text: str) -> str:
        target = self.path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", f"{name}: {text}")
        return self.git("rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path / "repo")


def run(capsys: pytest.CaptureFixture[str], *argv: object) -> tuple[int, dict, str]:
    code = ds.main([str(item) for item in argv])
    captured = capsys.readouterr()
    return code, json.loads(captured.out), captured.err


# --- config version ---------------------------------------------------------


def test_version_is_the_last_commit_that_changed_the_rules(repo: Repo) -> None:
    rules = repo.commit(RULES, "one")
    head = repo.commit("other.py", "x")
    assert ds.config_version(repo.path, "HEAD") == (head, rules)


def test_a_schema_edit_is_not_a_config_change(repo: Repo) -> None:
    rules = repo.commit(RULES, "one")
    repo.commit(SCHEMA_FILE, "{}")
    assert ds.config_version(repo.path, "HEAD")[1] == rules


def test_a_side_branch_change_counts_from_its_merge(repo: Repo) -> None:
    repo.commit(RULES, "one")
    repo.git("checkout", "-q", "-b", "side")
    side = repo.commit(RULES, "two")
    repo.git("checkout", "-q", "main")
    repo.commit("other.py", "x")
    repo.git("merge", "-q", "--no-ff", "-m", "merge", "side")
    merge = repo.git("rev-parse", "HEAD")
    assert ds.config_version(repo.path, "HEAD") == (merge, merge)
    assert merge != side


def test_a_revert_is_a_new_version(repo: Repo) -> None:
    first = repo.commit(RULES, "one")
    repo.commit(RULES, "two")
    back = repo.commit(RULES, "one")
    assert ds.config_version(repo.path, "HEAD")[1] == back != first


@pytest.mark.parametrize("name", ["nope", "--all", ""])
def test_an_unknown_commit_names_the_fix(repo: Repo, name: str) -> None:
    repo.commit(RULES, "one")
    with pytest.raises(LoopError, match="git fetch origin main") as error:
        ds.config_version(repo.path, name)
    assert error.value.code == 2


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
    assert error.value.code == 2


def test_a_folder_with_no_repository_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(LoopError, match="git rev-parse failed") as error:
        ds.config_version(tmp_path, "HEAD")
    assert error.value.code == 2


def test_each_config_path_exists_and_covers_the_linked_rules() -> None:
    assert all((ROOT / path).exists() for path in ds.CONFIG_PATHS)
    charter = (ROOT / ds.FACTORY / "director.md").read_text(encoding="utf-8")
    section = charter.split("## Definition and authority", 1)[1].split("\n## ", 1)[0]
    named = set(re.findall(r"\]\(([^)#]+)", section)) | set(re.findall(r"`(router/\S+)`", section))
    rules = (DISPATCHER / "dispatcher.md").read_text(encoding="utf-8")
    linked = set(re.findall(r"\]\(\.\./((?!\.\.)[^)#]+)", rules))
    assert named
    assert linked
    named |= linked
    for name in named:
        path = f"{ds.FACTORY}/{name}"
        assert any(path == item or path.startswith(f"{item}/") for item in ds.CONFIG_PATHS), name


# --- pin --------------------------------------------------------------------


def test_the_first_pin_records_no_change() -> None:
    state = readme_example()
    result = ds.pin(state, "1", lambda: (A, A), NOW)
    assert state["config"] == pinned(A)
    assert (result["resumed"], result["changed"]) == (False, False)
    assert state["config_changes"] == []


def test_a_resumed_cycle_keeps_its_pin_and_reads_no_git() -> None:
    state = {**readme_example(), "config": pinned(A)}

    def fail() -> tuple[str, str]:
        raise AssertionError

    result = ds.pin(state, "1", fail, "later")
    assert result == {**pinned(A), "resumed": True, "changed": False}
    assert state["config"] == pinned(A)


def test_a_new_cycle_after_a_crash_records_the_change_once() -> None:
    state = {
        **readme_example(),
        "config": pinned(A),
        "last_cycle": {"run": "2", "finished_at": None},
        "active_workers": [{"issue": 9}, {"issue": 3}],
        "pending_launch": {"issue": 5},
    }
    assert ds.pin(state, "2", lambda: (B, B), NOW)["changed"] is True
    ds.pin(state, "2", lambda: (A, A), NOW)
    ds.pin(state, "3", lambda: (B, B), NOW)
    row = {"cycle": "2", "at": NOW, "from": A, "to": B, "issues": [3, 5, 9]}
    assert state["config_changes"] == [row]
    assert state["config"]["cycle"] == "3"


@pytest.mark.parametrize(
    "workers", [[{"thread_id": "t"}], ["x"], {"7": {}}, [{"issue": True}], None]
)
def test_a_change_with_an_unnamed_issue_is_refused(workers: object) -> None:
    state = {**readme_example(), "config": pinned(A), "active_workers": workers}
    with pytest.raises(LoopError, match="names no issue number") as error:
        ds.pin(state, "2", lambda: (B, B), NOW)
    assert error.value.code == 1


def test_only_the_newest_changes_stay() -> None:
    state = {**readme_example(), "config": pinned(A)}
    for number in range(2, 25):
        version = (A, B)[number % 2]
        ds.pin(state, str(number), lambda version=version: (version, version), NOW)
    cycles = [row["cycle"] for row in state["config_changes"]]
    assert cycles == [str(number) for number in range(5, 25)]


@pytest.mark.parametrize("cycle", ["", "  "])
def test_a_blank_cycle_is_refused(
    cycle: str, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = state_file.read_bytes()
    code, out, _ = run(capsys, "pin", "--state-file", state_file, "--cycle", cycle)
    assert code == 2
    assert "--cycle is empty" in out["error"]
    assert state_file.read_bytes() == before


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
            ds.pin({**readme_example(), **bad}, cycle, lambda: (B, B), NOW)


def test_a_broken_change_list_does_not_unpin_a_resumed_cycle() -> None:
    state = {**readme_example(), "config": pinned(A), "config_changes": None}
    assert ds.pin(state, "1", lambda: (B, B), NOW)["commit"] == A


def test_pin_command_writes_the_file_and_keeps_the_rest(
    repo: Repo, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = json.loads(state_file.read_text(encoding="utf-8"))
    rules = repo.commit(RULES, "one")
    base = ("pin", "--state-file", state_file, "--commit", "HEAD", "--repo", repo.path)
    code, out, _ = run(capsys, *base, "--cycle", "run-1")
    after = json.loads(state_file.read_text(encoding="utf-8"))
    assert code == 0
    assert out["version"] == after["config"]["version"] == rules
    assert {**after, "config": None} == {"config_changes": [], **before, "config": None}


def test_pin_dry_run_and_failure_leave_the_file_alone(
    repo: Repo, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = state_file.read_bytes()
    repo.commit(RULES, "one")
    base = ("pin", "--state-file", state_file, "--repo", repo.path, "--cycle", "1")
    assert run(capsys, *base, "--commit", "HEAD", "--dry-run")[0] == 0
    code, out, err = run(capsys, *base, "--commit", "nope")
    assert code == 2
    assert out["error"] in err
    assert state_file.read_bytes() == before


def test_a_compact_file_stays_compact(state_file: Path) -> None:
    state_file.write_text(json.dumps(readme_example()), encoding="utf-8")
    ds.save_state(ds.load_state(state_file))
    assert state_file.read_text(encoding="utf-8").count("\n") == 1


def test_a_saved_ledger_body_does_not_grow(state_file: Path) -> None:
    """GitHub refuses a comment over 65,536 characters."""
    skipped = [{"reason": "already merged", "issues": list(range(500))}]
    state = {**readme_example(), "skipped": skipped}
    rows = [f"  {json.dumps(k)}: {json.dumps(v, separators=(',', ':'))}" for k, v in state.items()]
    text = "Ledger.\n\n```json\n{\n" + ",\n".join(rows) + "\n}\n```\n"
    state_file.write_text(text, encoding="utf-8")
    ds.save_state(ds.load_state(state_file))
    assert state_file.read_text(encoding="utf-8") == text


def test_a_ledger_comment_body_keeps_its_text(state_file: Path) -> None:
    body = json.dumps(readme_example(), separators=(",", ":"))
    text = f"Dispatcher state ledger.\n\n```json\n{body}\n```\n\nDo not edit.\n"
    state_file.write_text(text, encoding="utf-8")
    ds.save_state(ds.load_state(state_file))
    assert state_file.read_text(encoding="utf-8") == text


def test_a_body_with_two_blocks_is_refused(state_file: Path) -> None:
    state_file.write_text("```json\n{}\n```\n```json\n{}\n```\n", encoding="utf-8")
    with pytest.raises(LoopError, match="cannot read the state file"):
        ds.load_state(state_file)


# --- check ------------------------------------------------------------------


def test_the_readme_example_meets_the_schema_in_full() -> None:
    example = readme_example()
    assert ds.check(example) == ([], [])
    schema = ds.load_schema()
    assert list(example) == schema["required"] == list(schema["properties"])


def test_each_schema_default_is_the_readme_value() -> None:
    example = readme_example()
    fields = ds.load_schema()["properties"]
    defaults = {name: rule["default"] for name, rule in fields.items() if "default" in rule}
    assert defaults == {name: example[name] for name in defaults}


def test_the_schema_agrees_with_the_attempts_reader() -> None:
    fields = ds.load_schema()["properties"]
    finished = fields["finished"]["items"]["properties"]
    assert fields["schema"]["const"] == attempts.SCHEMA
    assert set(finished["outcome"]["enum"]) == set(attempts.OUTCOMES)
    for name in ("finished", "active_workers"):
        row = fields[name]["items"]["properties"]["attempts"]["items"]
        assert set(row["properties"]["kind"]["enum"]) == set(attempts.KINDS)


@pytest.mark.parametrize(
    "rows", [None, [], [{"run": "r", "kind": "launch"}], [{"run": "", "kind": "launch"}], "x"]
)
def test_the_schema_and_the_attempts_reader_accept_the_same_rows(rows: object) -> None:
    entry = {"issue": 1, "outcome": "merged", "attempts": rows}
    try:
        attempts._runs(entry)
        readable = True
    except attempts.LedgerReadError:
        readable = False
    problems, _ = ds.check({**readme_example(), "finished": [entry]})
    assert readable == (not problems)


@pytest.mark.parametrize("name", list(readme_example()))
def test_each_missing_section_is_a_problem_with_a_fix(name: str) -> None:
    state = readme_example()
    del state[name]
    problems, _ = ds.check(state)
    assert [row["path"] for row in problems] == [name]
    assert ("last good record" in problems[0]["fix"]) == (name in ds.LIVE_LISTS)
    assert problems[0]["fix"]


@pytest.mark.parametrize("name", ds.LIVE_LISTS)
def test_an_empty_value_for_a_live_list_needs_the_last_good_record(name: str) -> None:
    problems, _ = ds.check({**readme_example(), name: None})
    assert [(row["path"], row["fix"]) for row in problems] == [(name, ds.RESTORE)]


def test_a_wrong_type_and_a_bad_outcome_are_problems() -> None:
    state = {**readme_example(), "cycle": "x", "finished": [{"issue": 1, "outcome": "done"}]}
    assert [row["path"] for row in ds.check(state)[0]] == ["cycle", "finished.0.outcome"]


def test_a_train_entry_must_be_an_object() -> None:
    state = {**readme_example(), "merge_train": {"waiting": [None], "active": None}}
    assert [row["path"] for row in ds.check(state)[0]] == ["merge_train.waiting.0"]


def test_unknown_fields_and_old_workers_are_warnings() -> None:
    workers = [{"issue": 7597}, {"issue": 1, "config_version": A}]
    state = {**readme_example(), "notes": "cycle 214", "active_workers": workers}
    problems, warnings = ds.check(state)
    assert problems == []
    assert [row["path"] for row in warnings] == ["notes", "active_workers.0.config_version"]


def test_check_command_exit_codes(state_file: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(capsys, "check", "--state-file", state_file)[0] == 0
    state_file.write_text('{"cycle": 1}', encoding="utf-8")
    code, out, _ = run(capsys, "check", "--state-file", state_file)
    assert (code, out["ok"]) == (1, False)


@pytest.mark.parametrize("text", ["", "[]", "{", '{"a": NaN}', "```json\n[\n```"])
def test_an_unreadable_file_is_a_config_error(
    text: str, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    state_file.write_text(text, encoding="utf-8")
    code, out, _ = run(capsys, "check", "--state-file", state_file)
    assert code == 2
    assert str(state_file) in out["error"]


def test_a_missing_or_binary_file_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "check", "--state-file", tmp_path / "none.json")[0] == 2
    (tmp_path / "bin").write_bytes(b"\xff\xfe")
    assert run(capsys, "check", "--state-file", tmp_path / "bin")[0] == 2


# --- upgrade ----------------------------------------------------------------


def test_upgrade_adds_sections_once_and_keeps_a_backup(
    state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old = {
        **readme_example(),
        "notes": "cycle 214",
        "finished": [{"issue": 1, "outcome": "merged"}],
    }
    del old["merge_train"], old["config"]
    state_file.write_text(json.dumps(old), encoding="utf-8")
    before = state_file.read_bytes()
    command = ("upgrade", "--state-file", state_file, "--history-checked")
    code, out, _ = run(capsys, *command)
    new = json.loads(state_file.read_text(encoding="utf-8"))
    assert (code, out["added"]) == (0, ["config", "merge_train"])
    assert new == {**old, "config": None, "merge_train": {"waiting": [], "active": None}}
    backups = list(state_file.parent.glob("state.json.bak-*"))
    assert [path.read_bytes() for path in backups] == [before]
    assert str(backups[0]) in out["restore"]
    assert run(capsys, *command)[1] == {"added": [], "set_by_hand": [], "restore": None}
    assert list(state_file.parent.glob("state.json.bak-*")) == backups


def test_a_second_upgrade_never_replaces_a_backup(
    state_file: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ds, "utc_now", lambda: NOW)
    command = ("upgrade", "--state-file", state_file, "--history-checked")
    state_file.write_text('{"cycle": 1}', encoding="utf-8")
    state_file.chmod(0o600)
    assert run(capsys, *command)[0] == 0
    state_file.write_text('{"cycle": 2}', encoding="utf-8")
    assert run(capsys, *command)[0] == 2
    backup = next(state_file.parent.glob("state.json.bak-*"))
    assert backup.read_text(encoding="utf-8") == '{"cycle": 1}'
    assert backup.stat().st_mode == state_file.stat().st_mode
    assert state_file.read_text(encoding="utf-8") == '{"cycle": 2}'


@pytest.mark.parametrize("name", ds.HISTORY_SECTIONS)
def test_upgrade_refuses_to_hide_history(
    name: str, state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old = readme_example()
    del old[name]
    state_file.write_text(json.dumps(old), encoding="utf-8")
    before = state_file.read_bytes()
    code, out, _ = run(capsys, "upgrade", "--state-file", state_file)
    assert code == 1
    assert name in out["error"]
    assert "--history-checked" in out["error"]
    assert state_file.read_bytes() == before


def test_upgrade_reports_what_a_person_must_set() -> None:
    state = readme_example()
    names = ["mode", "active_workers", "finished", "cutover"]
    for name in names:
        del state[name]
    added, left = ds.upgrade(state, history_checked=True)
    assert added == []
    assert sorted(left) == sorted(names)


def test_upgrade_refuses_another_schema() -> None:
    with pytest.raises(LoopError, match="factory-dispatcher-state/v2"):
        ds.upgrade({"schema": "factory-dispatcher-state/v2"}, history_checked=True)


def test_upgrade_dry_run_writes_nothing(
    state_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    state_file.write_text("{}", encoding="utf-8")
    command = ("upgrade", "--state-file", state_file, "--history-checked", "--dry-run")
    assert "skipped" in run(capsys, *command)[1]["added"]
    assert state_file.read_text(encoding="utf-8") == "{}"


def test_a_failed_write_is_reported(
    state_file: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*_: object) -> None:
        raise OSError(28, "No space left on device")

    state_file.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(ds, "atomic_write_text", full)
    code, out, _ = run(capsys, "upgrade", "--state-file", state_file, "--history-checked")
    assert code == 2
    assert "No space left" in out["error"]


def test_the_dispatcher_rules_pin_and_copy_the_config_version() -> None:
    """The commands do nothing if no step of the cycle names them."""
    rules = " ".join((DISPATCHER / "dispatcher.md").read_text(encoding="utf-8").split())
    steps = re.split(r" (?=\d+\. )", rules)
    first = next(step for step in steps if step.startswith("1. Read the state file"))
    assert "[pin the config version](README.md#config-version)" in first
    assert "at the pinned commit" in first
    reservation = next(step for step in steps if "to the reservation as" in step)
    assert "`config_version`" in reservation
    headings = (DISPATCHER / "README.md").read_text(encoding="utf-8").splitlines()
    assert "## Config version" in headings
