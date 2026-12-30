"""change_record.py decides whether an instruction change reached every carrier."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "src/claude/skills/skillopt/scripts/change_record.py"
sys.path.insert(0, str(SCRIPT.parent))
try:
    import _change_sweep
    import change_record
finally:
    sys.path.remove(str(SCRIPT.parent))

EVIDENCE_KIND = {
    "ruling-reversal": "ruling",
    "superseded-route": "audit",
    "escalation-path": "failure",
    "failure-rule": "failure",
    "gate-threshold": "measurement",
    "schema-drift": "audit",
}


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _commit(repo: Path) -> None:
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    _git(repo, "add", "-A")
    _git(repo, *who, "commit", "-q", "-m", "test")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    (root / "rule.md").write_text("Local workers go first.\n", encoding="utf-8")
    _commit(root)
    return root


def _record(**changes: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "schema": "instruction-change/1",
        "type": "ruling-reversal",
        "rule": "Local workers go first.",
        "evidence": [
            {"kind": "ruling", "ref": "issue 12", "date": "2026-12-12", "result": "reversed"}
        ],
        "carriers": [{"path": "rule.md", "must_contain": "Local workers go first"}],
        "retired": ["hosted workers go first"],
        "history": [],
        "exclude": [],
        "live_carriers": [],
        "verification": {"command": "pytest", "before": "3 failed", "after": "3 passed"},
    }
    record.update(changes)
    return record


Check = Callable[..., tuple[int, str, str]]


@pytest.fixture
def check(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Check:
    def run(record: Any, where: Path | None = None) -> tuple[int, str, str]:
        path = tmp_path / "change.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        code = change_record.main(["check", "--repo", str(where or repo), "--record", str(path)])
        out, err = capsys.readouterr()
        return code, out, err

    return run


def test_a_change_that_reached_every_file_exits_zero(check: Check) -> None:
    code, out, _ = check(_record())
    assert code == 0
    assert (
        out
        == "PROPAGATED: ruling-reversal, 1 carriers, 1 files swept, 0 with uncommitted changes\n"
    )


def test_a_document_that_states_the_old_rule_is_open(repo: Path, check: Check) -> None:
    (repo / "doc.md").write_text("Intro.\n\nHosted workers go first.\n", encoding="utf-8")
    code, out, _ = check(_record())
    assert code == 1
    assert "OPEN retired-text doc.md:3: hosted workers go first" in out
    assert out.endswith("CHANGED_NOT_PROPAGATED: ruling-reversal, 1 open\n")


@pytest.mark.parametrize(
    ("text", "line"),
    [
        ("Hosted workers\ngo first.", 1),
        ("Hosted workers\r\ngo first.", 1),
        ("x\n\n> Hosted workers\n> go first.", 3),
        ("x\n# Hosted\n#   workers go first", 2),
        ("// Hosted workers\n// go first", 1),
        ("**Hosted** workers go *first*", 1),
        ("_Hosted workers_ go `first`", 1),
        ("<b>Hosted</b> workers<br/>go first", 1),
        ("\nHosted [workers](docs/w.md) go first", 2),
        ("Hosted [workers][w] go first", 1),
        ("Hosted \u201cworkers\u201d go first", 1),
        ("Hosted\u00a0workers go first", 1),
        ("Ho\u00adsted workers go \ufb01rst", 1),
        ("a = (\n    'Hosted workers '\n    'go first'\n)", 2),
        ('{"prompt": "Rules.\\nHosted workers\\ngo first"}', 1),
        ('{"prompt": "\\"Hosted workers\\" go first"}', 1),
        ("| a | b |\n|---|---|\n| x | Hosted workers go first |", 3),
    ],
)
def test_a_phrase_is_found_however_the_file_writes_it(
    repo: Path, check: Check, text: str, line: int
) -> None:
    (repo / "doc.md").write_bytes(text.encode("utf-8"))
    code, out, _ = check(_record())
    assert code == 1
    assert f"OPEN retired-text doc.md:{line}: hosted workers go first" in out
    assert "1 open" in out


@pytest.mark.parametrize(
    ("phrase", "text", "hit"),
    [
        ("docs/old-route.md", "Read [the route](docs/old-route.md).", True),
        ("use [the route](docs/old.md)", "Use [the route](docs/old.md) now", True),
        ("use [the route](docs/old.md)", "Use [the route](docs/new.md) now", False),
        ("--strict mode", "Run --strict mode", True),
        ("--strict mode", "--strict mode is on", True),
        ("--strict mode", "In restrict mode", False),
        ("must_retry_now", "call must_retry_now()", True),
        ("hosted  workers\ngo", "hosted workers go", True),
        ("hosted workers", "hosted and local workers", False),
    ],
)
def test_a_phrase_with_marks_of_its_own(
    repo: Path, check: Check, phrase: str, text: str, hit: bool
) -> None:
    (repo / "doc.md").write_text(text, encoding="utf-8")
    code, out, _ = check(_record(retired=[phrase]))
    assert (code, "retired-text doc.md:1" in out) == ((1, True) if hit else (0, False))


@pytest.mark.parametrize(
    "data",
    [
        "Hosted workers go first".encode("utf-16"),
        "Hosted workers go first".encode("utf-16-le"),
        "Hosted workers go first".encode("utf-16-be"),
        "Hosted workers go first".encode("utf-8-sig"),
        "caf\u00e9: hosted workers go first".encode("latin-1"),
        b"\0hosted workers go first",
    ],
)
def test_a_phrase_is_found_in_each_encoding(repo: Path, check: Check, data: bytes) -> None:
    (repo / "blob.bin").write_bytes(data)
    code, out, _ = check(_record())
    assert code == 1
    assert "OPEN retired-text blob.bin:1" in out


def test_a_phrase_in_latin_1_letters_is_found(repo: Path, check: Check) -> None:
    (repo / "doc.md").write_bytes("Die \u00dcberpr\u00fcfung".encode("latin-1"))
    assert check(_record(retired=["\u00fcberpr\u00fcfung"]))[0] == 1


def test_a_long_run_of_marks_does_not_stall_the_sweep(repo: Path, check: Check) -> None:
    noise = "hosted " + "> " * 40_000 + "_" * 40_000 + "[" * 40_000 + "](" * 40_000
    (repo / "doc.md").write_text(noise + "\nhosted workers\n", encoding="utf-8")
    start = time.monotonic()
    assert check(_record())[0] == 0
    assert time.monotonic() - start < 20


def test_a_phrase_with_no_ascii_word_is_found(repo: Path, check: Check) -> None:
    (repo / "doc.md").write_text("Zuerst: \u00dcberpr\u00fcfung", encoding="utf-8")
    assert check(_record(retired=["\u00fcberpr\u00fcfung"]))[0] == 1


def test_an_ignored_file_is_not_swept(repo: Path, check: Check) -> None:
    (repo / ".gitignore").write_text("scratch.md\n", encoding="utf-8")
    (repo / "scratch.md").write_text("hosted workers go first", encoding="utf-8")
    assert check(_record())[0] == 0


def test_a_link_to_a_swept_file_or_folder_is_read_once(repo: Path, check: Check) -> None:
    (repo / "docs").mkdir()
    (repo / "docs" / "a.md").write_text("Nothing old.", encoding="utf-8")
    (repo / "link.md").symlink_to("rule.md")
    (repo / "folder").symlink_to("docs")
    code, out, _ = check(_record())
    assert code == 0
    assert ", 2 files swept" in out


def test_a_link_to_an_ignored_file_is_read(repo: Path, check: Check) -> None:
    (repo / ".gitignore").write_text("scratch.md\n", encoding="utf-8")
    (repo / "scratch.md").write_text("hosted workers go first", encoding="utf-8")
    (repo / "link.md").symlink_to("scratch.md")
    assert "OPEN retired-text link.md:1" in check(_record())[1]


def _outside_link(repo: Path) -> str:
    (repo.parent / "outside.md").write_text("hosted workers go first", encoding="utf-8")
    (repo / "link.md").symlink_to(repo.parent / "outside.md")
    return "link.md: the link leaves the repository"


def _broken_link(repo: Path) -> str:
    (repo / "link.md").symlink_to("gone.md")
    return "link.md: No such file"


def _deleted_file(repo: Path) -> str:
    (repo / "doc.md").write_text("hosted workers go first", encoding="utf-8")
    _commit(repo)
    (repo / "doc.md").unlink()
    return "doc.md: No such file"


def _nested_repository(repo: Path) -> str:
    (repo / "nested").mkdir()
    _git(repo / "nested", "init", "-q")
    (repo / "nested" / "a.md").write_text("hosted workers go first", encoding="utf-8")
    _commit(repo / "nested")
    return "nested/: a nested repository"


def _linked_folder(repo: Path) -> str:
    (repo / "docs").mkdir()
    (repo / "docs" / "a.md").write_text("hosted workers go first", encoding="utf-8")
    _commit(repo)
    (repo / "docs").rename(repo.parent / "docs")
    (repo.parent / "docs" / "a.md").write_text("clean", encoding="utf-8")
    (repo / "docs").symlink_to(repo.parent / "docs")
    return "docs/a.md: its folder is a link"


@pytest.mark.parametrize(
    ("make", "exclude"),
    [
        (_outside_link, "link.md"),
        (_broken_link, "link.md"),
        (_deleted_file, "doc.md"),
        (_nested_repository, "nested"),
    ],
)
def test_what_the_sweep_cannot_read_is_open_unless_excluded(
    repo: Path, check: Check, make: Callable[[Path], str], exclude: str
) -> None:
    item = make(repo)
    code, out, _ = check(_record())
    assert code == 1
    assert f"OPEN unreadable {item}" in out
    code, out, _ = check(_record(exclude=[exclude]))
    assert code == 0
    assert f"EXCLUDED unreadable {item}" in out


def test_a_file_behind_a_linked_folder_is_open(repo: Path, check: Check) -> None:
    item = _linked_folder(repo)
    code, out, _ = check(_record())
    assert code == 1
    assert f"OPEN unreadable {item}" in out


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="needs file modes that bind")
def test_a_folder_git_cannot_open_is_open(repo: Path, check: Check) -> None:
    folder = repo / "locked"
    folder.mkdir()
    (folder / "a.md").write_text("hosted workers go first", encoding="utf-8")
    folder.chmod(0)
    try:
        code, out, _ = check(_record())
        allowed = check(_record(exclude=["locked"]))
    finally:
        folder.chmod(0o700)
    assert code == 1
    assert "could not open directory 'locked/'" in out
    assert allowed[0] == 0


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="needs file modes that bind")
def test_an_unreadable_file_is_open_not_clean(repo: Path, check: Check) -> None:
    (repo / "doc.md").write_text("hosted workers go first", encoding="utf-8")
    (repo / "doc.md").chmod(0)
    code, out, _ = check(_record())
    assert code == 1
    assert "OPEN unreadable doc.md" in out


def test_a_record_kept_in_the_repository_does_not_match_itself(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = repo / "change.json"
    path.write_text(json.dumps(_record()), encoding="utf-8")
    assert change_record.main(["check", "--repo", str(repo), "--record", str(path)]) == 0
    capsys.readouterr()


def test_dated_history_is_kept_and_its_neighbor_is_not(repo: Path, check: Check) -> None:
    history = [{"path": "log.md", "marker": "2026-12-01"}]
    (repo / "log.md").write_text("- 2026-12-01: hosted workers go first\n", encoding="utf-8")
    assert check(_record(history=history))[0] == 0
    with (repo / "log.md").open("a", encoding="utf-8") as handle:
        handle.write("- Now: hosted workers go first\n")
    code, out, _ = check(_record(history=history))
    assert code == 1
    assert "log.md:2" in out
    assert "log.md:1" not in out


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("log.md", "- 2026-12-01: ruling\n- hosted workers go first\n"),
        ("log.md", "## 2026-12-01\nhosted workers go first\n"),
        ("log.md", "2026-12-01\n===\nhosted workers go first\n"),
        ("log.md", "| 2026-12-01 | old |\n| now | hosted workers go first |\n"),
        ("log.md", "> 2026-12-01: ruling\n>\n> hosted workers go first\n"),
        ("log.md", "> - 2026-12-01: ruling\n> - hosted workers go first\n"),
        ("log.md", "2026-12-01: hosted workers\n\ngo first\n"),
        ("log.md.tmpl", "- 2026-12-01: ruling\n- hosted workers go first\n"),
        ("log.py", "# 2026-12-01: ruling\nRULE = 'hosted workers go first'\n"),
        ("log.yaml", "was: 2026-12-01\nrule: hosted workers go first\n"),
    ],
)
def test_a_marker_excuses_only_its_own_block(
    repo: Path, check: Check, name: str, text: str
) -> None:
    (repo / name).write_text(text, encoding="utf-8")
    code, _, err = check(_record(history=[{"path": name, "marker": "2026-12-01"}]))
    assert code == 1, err


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("log.md", "Until 2026-12-01 the rule was:\nhosted workers\ngo first.\n"),
        ("log.md", "> 2026-12-01: hosted workers\n> go first\n"),
        ("log.md.tmpl", "- 2026-12-01:\n  hosted workers go first\n"),
        ("log.md", "| 2026-12-01 | hosted workers go first |\n"),
        ("log.py", "RULE = 'local'  # 2026-12-01: hosted workers go first\n"),
    ],
)
def test_a_marker_excuses_the_whole_block(repo: Path, check: Check, name: str, text: str) -> None:
    (repo / name).write_text(text, encoding="utf-8")
    code, out, _ = check(_record(history=[{"path": name, "marker": "2026-12-01"}]))
    assert code == 0, out


def test_an_excluded_hit_is_shown_but_not_open(repo: Path, check: Check) -> None:
    (repo / "tests").mkdir()
    (repo / "tests" / "a.md").write_text("hosted workers go first", encoding="utf-8")
    (repo / "tests-old.md").write_text("hosted workers go first", encoding="utf-8")
    code, out, _ = check(_record(exclude=["tests/"]))
    assert code == 1
    assert "EXCLUDED retired-text tests/a.md:1" in out
    assert "OPEN retired-text tests-old.md:1" in out


def test_a_missing_or_stale_carrier_is_open(repo: Path, check: Check) -> None:
    (repo / "b.md").write_text("Nothing yet.\n", encoding="utf-8")
    carriers = [
        {"path": "gone.md", "must_contain": "x"},
        {"path": "b.md", "must_contain": "Local workers go first"},
    ]
    code, out, _ = check(_record(carriers=carriers))
    assert code == 1
    assert "OPEN carrier-missing gone.md" in out
    assert "OPEN carrier-stale b.md" in out


def test_a_carrier_must_be_in_the_last_commit(repo: Path, check: Check) -> None:
    def item(name: str) -> str:
        carriers = [{"path": name, "must_contain": "Local workers go first"}]
        return check(_record(carriers=carriers))[1]

    (repo / ".gitignore").write_text("ignored.md\n", encoding="utf-8")
    for name in ("ignored.md", "new.md"):
        (repo / name).write_text("Local workers go first", encoding="utf-8")
        assert f"OPEN carrier-uncommitted {name}" in item(name)
    (repo / "link.md").symlink_to("rule.md")
    assert "OPEN" not in item("link.md")
    with (repo / "rule.md").open("a", encoding="utf-8") as handle:
        handle.write("One more line.\n")
    assert "OPEN carrier-uncommitted rule.md" in item("rule.md")
    assert "OPEN carrier-uncommitted link.md" in item("link.md")


def test_the_status_counts_uncommitted_files(repo: Path, check: Check) -> None:
    (repo / "new.md").write_text("Nothing old.", encoding="utf-8")
    assert check(_record())[1].endswith("2 files swept, 1 with uncommitted changes\n")


def test_a_carrier_can_mark_its_text(repo: Path, check: Check) -> None:
    (repo / "rule.md").write_text("**Local workers**\ngo `first`.\n", encoding="utf-8")
    _commit(repo)
    assert check(_record())[0] == 0


def test_a_live_carrier_needs_a_read_back(check: Check) -> None:
    code, out, _ = check(_record(live_carriers=[{"name": "job body", "readback": " "}]))
    assert code == 1
    assert "OPEN live-carrier-unread job body" in out
    read = [{"name": "job body", "readback": "2026-12-12: line 4 has the new rule"}]
    assert check(_record(live_carriers=read))[0] == 0


@pytest.mark.parametrize(
    ("before", "after", "item"),
    [("", "3 passed", "verification-missing before"), ("same", " same ", "verification-flat")],
)
def test_a_check_that_shows_no_change_is_open(
    check: Check, before: str, after: str, item: str
) -> None:
    proof = {"command": "pytest", "before": before, "after": after}
    code, out, _ = check(_record(verification=proof))
    assert code == 1
    assert f"OPEN {item}" in out


def test_the_check_never_runs_the_recorded_command(repo: Path, check: Check) -> None:
    proof = {"command": f"touch {repo / 'ran'}", "before": "a", "after": "b"}
    assert check(_record(verification=proof))[0] == 0
    assert not (repo / "ran").exists()


@pytest.mark.parametrize("kind", sorted(change_record.KINDS))
@pytest.mark.parametrize("change_type", sorted(EVIDENCE_KIND))
def test_each_type_takes_only_the_evidence_that_can_settle_it(
    check: Check, change_type: str, kind: str
) -> None:
    evidence = [{"kind": kind, "ref": "r", "date": "2026-12-12", "result": "x"}]
    code, _, err = check(_record(type=change_type, evidence=evidence))
    fits = kind in change_record.TYPES[change_type]
    assert code == (0 if fits else 2), err


def test_the_type_table_matches_the_six_known_types() -> None:
    assert set(change_record.TYPES) == set(EVIDENCE_KIND)
    for change_type, kind in EVIDENCE_KIND.items():
        assert kind in change_record.TYPES[change_type]


@pytest.mark.parametrize("change_type", ["failure-rule", "gate-threshold"])
def test_a_new_rule_may_retire_no_text(check: Check, change_type: str) -> None:
    evidence = [
        {"kind": EVIDENCE_KIND[change_type], "ref": "r", "date": "2026-12-12", "result": "x"}
    ]
    code, out, _ = check(_record(type=change_type, evidence=evidence, retired=[]))
    assert code == 0
    assert "0 files swept" in out


@pytest.mark.parametrize(
    "changes",
    [
        {"schema": "instruction-change/2"},
        {"type": "taste"},
        {"type": ["ruling-reversal"]},
        {"rule": ""},
        {"extra": 1},
        {"evidence": []},
        {"evidence": "ruling"},
        {"evidence": [{"kind": "ruling"}]},
        {"evidence": [{"kind": "hunch", "ref": "r", "date": "2026-12-12", "result": "x"}]},
        {"evidence": [{"kind": "ruling", "ref": "r", "date": "12 Dec", "result": "x"}]},
        {"evidence": [{"kind": "ruling", "ref": "r", "date": "20261212", "result": "x"}]},
        {"evidence": [{"kind": "ruling", "ref": "r", "date": "2026-W50-6", "result": "x"}]},
        {"evidence": [{"kind": ["ruling"], "ref": "r", "date": "2026-12-12", "result": "x"}]},
        {"carriers": []},
        {"carriers": [{"path": "/etc/passwd", "must_contain": "x"}]},
        {"carriers": [{"path": "../x.md", "must_contain": "x"}]},
        {"carriers": [{"path": "a\\b.md", "must_contain": "x"}]},
        {"carriers": [{"path": "rule.md", "must_contain": ""}]},
        {"retired": []},
        {"retired": [" "]},
        {"retired": ["** ... **"]},
        {"retired": ["hosted\0workers"]},
        {"retired": ["hosted \ud800"]},
        {"carriers": [{"path": "rule\0.md", "must_contain": "x"}]},
        {"carriers": [{"path": "rule.md", "must_contain": "**"}]},
        {"history": [{"path": "log.md", "marker": "old"}]},
        {"history": [{"path": "log.md", "marker": "2026-02-31"}]},
        {"exclude": ["."]},
        {"exclude": ["../x"]},
        {"exclude": ["rule.md"]},
        {"live_carriers": [{"name": "job"}]},
        {"verification": {"command": "x"}},
    ],
)
def test_an_invalid_record_exits_two(check: Check, changes: dict[str, Any]) -> None:
    code, out, err = check(_record(**changes))
    assert code == 2
    assert out == ""
    assert err.startswith("change_record: ")


@pytest.mark.parametrize("record", [[], None, "x"])
def test_a_record_that_is_not_an_object_exits_two(check: Check, record: Any) -> None:
    assert check(record)[0] == 2


def test_a_record_without_live_carriers_exits_two(check: Check) -> None:
    record = _record()
    del record["live_carriers"]
    assert check(record)[0] == 2


def test_a_carrier_link_that_leaves_the_repository_exits_two(repo: Path, check: Check) -> None:
    (repo.parent / "out.md").write_text("Local workers go first", encoding="utf-8")
    (repo / "out.md").symlink_to(repo.parent / "out.md")
    code, _, err = check(
        _record(carriers=[{"path": "out.md", "must_contain": "Local workers go first"}])
    )
    assert code == 2
    assert "leaves the repository" in err


def test_a_folder_below_the_root_exits_two(repo: Path, check: Check) -> None:
    (repo / "docs").mkdir()
    (repo / "docs" / "rule.md").write_text("Local workers go first.", encoding="utf-8")
    code, _, err = check(_record(), repo / "docs")
    assert code == 2
    assert "--repo must be the repository root" in err


def test_a_folder_with_no_repository_exits_two(tmp_path: Path, check: Check) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    code, _, err = check(_record(), plain)
    assert code == 2
    assert "git rev-parse failed" in err


def test_each_git_call_turns_off_the_program_a_repository_can_name(
    check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []
    real = subprocess.run

    def spy(command: list[str], **kwargs: Any) -> Any:
        calls.append(command)
        return real(command, **kwargs)

    monkeypatch.setattr(_change_sweep.subprocess, "run", spy)
    assert check(_record())[0] == 0
    assert calls
    assert all("core.fsmonitor=false" in command for command in calls)


@pytest.mark.skipif(os.name == "nt", reason="the filter is a shell command")
@pytest.mark.parametrize("driver", ["x", "a=b.c"])
def test_the_check_runs_no_content_filter_that_the_repository_names(
    repo: Path, check: Check, driver: str
) -> None:
    ran = repo.parent / "ran"
    (repo / ".gitattributes").write_text(f"doc.md filter={driver}\n", encoding="utf-8")
    (repo / "doc.md").write_text("one", encoding="utf-8")
    _commit(repo)
    _git(repo, "config", f"filter.{driver}.clean", f"touch '{ran}'; cat")
    _git(repo, "config", f"filter.{driver}.required", "true")
    (repo / "doc.md").write_text("two", encoding="utf-8")
    code, out, _ = check(_record())
    assert code == 0
    assert "1 with uncommitted changes" in out
    assert not ran.exists()
    _git(repo, "status")
    assert ran.exists(), "the filter never runs, so this test proves nothing"


def test_a_git_timeout_exits_two(check: Check, monkeypatch: pytest.MonkeyPatch) -> None:
    def slow(*args: Any, **kwargs: Any) -> None:
        raise subprocess.TimeoutExpired("git", 1)

    monkeypatch.setattr(_change_sweep.subprocess, "run", slow)
    assert check(_record())[0] == 2


def test_a_git_hook_environment_does_not_move_the_sweep(
    repo: Path, tmp_path: Path, check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = tmp_path / "other"
    other.mkdir()
    _git(other, "init", "-q")
    (repo / "doc.md").write_text("hosted workers go first", encoding="utf-8")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    monkeypatch.setenv("GIT_INDEX_FILE", str(other / "none"))
    assert "OPEN retired-text doc.md:1" in check(_record())[1]


@pytest.mark.skipif(os.name == "nt", reason="the file name is not valid there")
def test_a_file_name_cannot_forge_a_line(repo: Path, check: Check) -> None:
    (repo / "a\nPROPAGATED: x\x1b[2K.md").write_text("hosted workers go first", encoding="utf-8")
    _, out, _ = check(_record())
    assert "OPEN retired-text a\\nPROPAGATED: x\\x1b[2K.md:1" in out
    assert len(out.splitlines()) == 2


def test_a_record_nested_too_deep_exits_two(repo: Path) -> None:
    path = repo.parent / "deep.json"
    path.write_text("[" * 200_000, encoding="utf-8")
    assert change_record.main(["check", "--repo", str(repo), "--record", str(path)]) == 2


def test_a_narrow_console_does_not_stop_the_report(repo: Path) -> None:
    (repo / "doc.md").write_text("\u00dcber alles: \u4e2d\u6587", encoding="utf-8")
    path = repo.parent / "change.json"
    path.write_text(json.dumps(_record(retired=["\u4e2d\u6587"])), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "check", "--repo", str(repo), "--record", str(path)],
        capture_output=True,
        check=False,
        env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"},
    )
    assert done.returncode == 1, done.stderr
    assert rb"retired-text doc.md:1: \u4e2d\u6587" in done.stdout


def test_the_cli_reports_an_unreadable_record_and_missing_arguments(repo: Path) -> None:
    def run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False
        )

    missing = run("check", "--repo", str(repo), "--record", str(repo / "none.json"))
    assert missing.returncode == 2
    assert "cannot read the record" in missing.stderr
    (repo / "bad.json").write_text("{", encoding="utf-8")
    assert run("check", "--repo", str(repo), "--record", str(repo / "bad.json")).returncode == 2
    assert run("check").returncode == 2
    assert run("--help").returncode == 0
