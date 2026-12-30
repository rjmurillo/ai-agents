"""The record is checked, and each unproved claim is an open item."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.skills.skillopt.change_record.conftest import (
    SCRIPT,
    Check,
    change_record,
    commit,
    git,
    make_record,
    symlink,
)

FAILURE = [{"kind": "failure", "ref": "r", "date": "2026-12-12", "result": "3 of 9"}]
EVIDENCE_KIND = {
    "ruling-reversal": "ruling",
    "superseded-route": "audit",
    "escalation-path": "failure",
    "failure-rule": "failure",
    "gate-threshold": "measurement",
    "schema-drift": "audit",
}


def test_a_change_that_reached_every_file_exits_zero(check: Check) -> None:
    code, out, _ = check(make_record())
    assert code == 0
    assert (
        out
        == "PROPAGATED: ruling-reversal, 1 carriers, 1 files swept, 0 with uncommitted changes\n"
    )


def test_a_missing_or_stale_carrier_is_open(repo: Path, check: Check) -> None:
    (repo / "b.md").write_text("Nothing yet.\n", encoding="utf-8")
    carriers = [
        {"path": "gone.md", "must_contain": "x"},
        {"path": "b.md", "must_contain": "Local workers go first"},
    ]
    code, out, _ = check(make_record(carriers=carriers))
    assert code == 1
    assert "OPEN carrier-missing gone.md" in out
    assert "OPEN carrier-stale b.md" in out


def test_a_carrier_must_be_in_the_last_commit(repo: Path, check: Check) -> None:
    def item(name: str) -> str:
        carriers = [{"path": name, "must_contain": "Local workers go first"}]
        return check(make_record(carriers=carriers))[1]

    (repo / ".gitignore").write_text("ignored.md\n", encoding="utf-8")
    for name in ("ignored.md", "new.md"):
        (repo / name).write_text("Local workers go first", encoding="utf-8")
        assert f"OPEN carrier-uncommitted {name}" in item(name)
    symlink(repo / "link.md", "rule.md")
    assert "OPEN carrier-uncommitted link.md" in item("link.md")
    commit(repo)
    assert "OPEN" not in item("link.md")
    with (repo / "rule.md").open("a", encoding="utf-8") as handle:
        handle.write("One more line.\n")
    assert "OPEN carrier-uncommitted rule.md" in item("rule.md")
    assert "OPEN carrier-uncommitted link.md" in item("link.md")


def _relink(link: Path, target: str) -> None:
    link.unlink()
    symlink(link, target)


def test_each_link_to_a_carrier_must_be_in_the_last_commit(repo: Path, check: Check) -> None:
    def item(name: str) -> str:
        carriers = [{"path": name, "must_contain": "Local workers go first"}]
        return check(make_record(carriers=carriers))[1]

    (repo / "old.md").write_text("Another rule.", encoding="utf-8")
    for folder in ("docs", "past"):
        (repo / folder).mkdir()
        (repo / folder / "a.md").write_text("Local workers go first", encoding="utf-8")
    symlink(repo / "link.md", "old.md")
    symlink(repo / "outer.md", "link.md")
    symlink(repo / "folder", "past")
    commit(repo)
    assert "OPEN" not in item("folder/a.md")
    _relink(repo / "link.md", "rule.md")
    _relink(repo / "folder", "docs")
    for name in ("link.md", "outer.md", "folder/a.md"):
        assert f"OPEN carrier-uncommitted {name}" in item(name)
    commit(repo)
    for name in ("link.md", "outer.md", "folder/a.md"):
        assert "OPEN" not in item(name)


def test_a_parent_step_after_a_link_starts_at_its_target(repo: Path, check: Check) -> None:
    def item(name: str) -> str:
        carriers = [{"path": name, "must_contain": "Local workers go first"}]
        return check(make_record(carriers=carriers))[1]

    (repo / ".gitignore").write_text("docs/rule.md\n", encoding="utf-8")
    (repo / "docs" / "deep").mkdir(parents=True)
    for name in ("rule.md", "again.md", "deep/a.md"):
        (repo / "docs" / name).write_text("Local workers go first", encoding="utf-8")
    symlink(repo / "sub", "docs/deep")
    # `rule.md` in the root is in the commit, and `docs/rule.md` is ignored.
    symlink(repo / "link.md", "sub/../rule.md")
    # As plain text this target is the link itself.
    symlink(repo / "again.md", "sub/../again.md")
    commit(repo)
    assert "OPEN carrier-uncommitted link.md" in item("link.md")
    assert "OPEN" not in item("again.md")


def test_a_carrier_that_no_reader_can_open_is_not_accepted(repo: Path, check: Check) -> None:
    def result(name: str) -> tuple[int, str, str]:
        carriers = [{"path": name, "must_contain": "Local workers go first"}]
        evidence = [{"kind": "failure", "ref": "r", "date": "2026-12-12", "result": "x"}]
        record = make_record(type="failure-rule", evidence=evidence, carriers=carriers, retired=[])
        return check(record)

    symlink(repo / "gone.md", "missing/../rule.md")
    symlink(repo / "loop", "loop")
    symlink(repo / "round.md", "loop/../rule.md")
    commit(repo)
    assert "OPEN carrier-missing gone.md" in result("gone.md")[1]
    code, _, err = result("round.md")
    assert code == 2
    assert "cannot read the carrier round.md" in err


def test_a_carrier_link_through_a_place_outside_is_open(repo: Path, check: Check) -> None:
    symlink(repo.parent / "alias", repo)
    symlink(repo / "outside.md", repo.parent / "alias" / "rule.md")
    symlink(repo / "inside.md", repo.resolve() / "rule.md")
    commit(repo)
    for name, found in (("outside.md", True), ("inside.md", False)):
        carriers = [{"path": name, "must_contain": "Local workers go first"}]
        item = f"OPEN carrier-uncommitted {name}"
        assert (item in check(make_record(carriers=carriers))[1]) is found


def test_the_status_does_not_count_its_own_record(repo: Path) -> None:
    path = repo / "change.json"
    path.write_text(json.dumps(make_record()), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "check", "--repo", str(repo), "--record", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.endswith("0 with uncommitted changes\n")


def test_the_status_counts_uncommitted_files(repo: Path, check: Check) -> None:
    (repo / "new.md").write_text("Nothing old.", encoding="utf-8")
    assert check(make_record())[1].endswith("2 files swept, 1 with uncommitted changes\n")


def test_a_carrier_can_mark_its_text(repo: Path, check: Check) -> None:
    (repo / "rule.md").write_text("**Local workers**\ngo `first`.\n", encoding="utf-8")
    commit(repo)
    assert check(make_record())[0] == 0


def test_a_live_carrier_needs_a_read_back(check: Check) -> None:
    code, out, _ = check(make_record(live_carriers=[{"name": "job body", "readback": " "}]))
    assert code == 1
    assert "OPEN live-carrier-unread job body" in out
    read = [{"name": "job body", "readback": "2026-12-12: line 4 has the new rule"}]
    assert check(make_record(live_carriers=read))[0] == 0


@pytest.mark.parametrize(
    ("before", "after", "item"),
    [
        ("", "3 passed", "verification-missing before"),
        ("3 failed", " ", "verification-missing after"),
        ("3 failed", None, "verification-missing after"),
        ("same", " same ", "verification-flat"),
    ],
)
def test_a_check_that_shows_no_change_is_open(
    check: Check, before: str, after: str | None, item: str
) -> None:
    proof = {"command": "pytest", "before": before, "after": after}
    code, out, _ = check(make_record(verification=proof))
    assert code == 1
    assert f"OPEN {item}" in out


def test_the_check_never_runs_the_recorded_command(repo: Path, check: Check) -> None:
    proof = {"command": f"touch {repo / 'ran'}", "before": "a", "after": "b"}
    assert check(make_record(verification=proof))[0] == 0
    assert not (repo / "ran").exists()


@pytest.mark.parametrize("kind", sorted(change_record.KINDS))
@pytest.mark.parametrize("change_type", sorted(EVIDENCE_KIND))
def test_each_type_takes_only_the_evidence_that_can_settle_it(
    check: Check, change_type: str, kind: str
) -> None:
    evidence = [{"kind": kind, "ref": "r", "date": "2026-12-12", "result": "x"}]
    code, _, err = check(make_record(type=change_type, evidence=evidence))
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
    code, out, _ = check(make_record(type=change_type, evidence=evidence, retired=[]))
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
        {"retired": ["Open [the guide](docs/old.md) first"]},
        {"retired": ["Open [the guide][old] first"]},
        {"retired": ["See __[the guide](docs/old.md)__ first"]},
        {"retired": ["See [`rules[0]`](docs/old.md) first"]},
        {"retired": ["see[the guide](docs/old.md)"]},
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
        {"live_carriers": [{"name": " ", "readback": "x"}]},
        {"evidence": [{"kind": "ruling", "ref": "", "date": "2026-12-12", "result": "x"}]},
        {"evidence": [{"kind": "ruling", "ref": "r", "date": "2026-12-12", "result": ""}]},
        {"verification": {"command": "x"}},
    ],
)
def test_an_invalid_record_exits_two(check: Check, changes: dict[str, Any]) -> None:
    code, out, err = check(make_record(**changes))
    assert code == 2
    assert out == ""
    assert err.startswith("change_record: ")


@pytest.mark.parametrize("record", [[], None, "x"])
def test_a_record_that_is_not_an_object_exits_two(check: Check, record: Any) -> None:
    assert check(record)[0] == 2


def test_a_record_without_live_carriers_exits_two(check: Check) -> None:
    record = make_record()
    del record["live_carriers"]
    assert check(record)[0] == 2


def test_a_carrier_link_that_leaves_the_repository_exits_two(repo: Path, check: Check) -> None:
    (repo.parent / "out.md").write_text("Local workers go first", encoding="utf-8")
    symlink(repo / "out.md", repo.parent / "out.md")
    code, _, err = check(
        make_record(carriers=[{"path": "out.md", "must_contain": "Local workers go first"}])
    )
    assert code == 2
    assert "leaves the repository" in err


@pytest.mark.skipif(os.name == "nt", reason="the file name is not valid there")
def test_a_file_name_cannot_forge_a_line(repo: Path, check: Check) -> None:
    (repo / "a\nPROPAGATED: x\x1b[2K.md").write_text("hosted workers go first", encoding="utf-8")
    _, out, _ = check(make_record())
    assert "OPEN retired-text a\\nPROPAGATED: x\\x1b[2K.md:1" in out
    assert len(out.splitlines()) == 2


def test_a_record_nested_too_deep_exits_two(repo: Path) -> None:
    path = repo.parent / "deep.json"
    path.write_text("[" * 200_000, encoding="utf-8")
    assert change_record.main(["check", "--repo", str(repo), "--record", str(path)]) == 2


def test_a_narrow_console_does_not_stop_the_report(repo: Path) -> None:
    (repo / "doc.md").write_text("\u00dcber alles: \u4e2d\u6587", encoding="utf-8")
    path = repo.parent / "change.json"
    path.write_text(json.dumps(make_record(retired=["\u4e2d\u6587"])), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "check", "--repo", str(repo), "--record", str(path)],
        capture_output=True,
        check=False,
        env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"},
    )
    assert done.returncode == 1, done.stderr
    assert rb"retired-text doc.md:1: \u4e2d\u6587" in done.stdout


@pytest.mark.skipif(not os.path.exists("/dev/full"), reason="needs a full device")
def test_a_report_that_cannot_be_written_exits_2(repo: Path) -> None:
    path = repo.parent / "change.json"
    path.write_text(json.dumps(make_record()), encoding="utf-8")
    with open("/dev/full", "w", encoding="utf-8") as full:
        done = subprocess.run(
            [sys.executable, str(SCRIPT), "check", "--repo", str(repo), "--record", str(path)],
            stdout=full,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            check=False,
        )
    assert done.returncode == 2
    assert "cannot write the report" in done.stderr
    assert "Traceback" not in done.stderr


def test_the_cli_reports_an_unreadable_record_and_missing_arguments(repo: Path) -> None:
    def run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    missing = run("check", "--repo", str(repo), "--record", str(repo / "none.json"))
    assert missing.returncode == 2
    assert "cannot read the record" in missing.stderr
    (repo / "bad.json").write_text("{", encoding="utf-8")
    assert run("check", "--repo", str(repo), "--record", str(repo / "bad.json")).returncode == 2
    assert run("check").returncode == 2
    assert run("--help").returncode == 0


@pytest.mark.parametrize("flag", ["--assume-unchanged", "--skip-worktree"])
def test_a_change_that_an_index_flag_hides_is_uncommitted(
    repo: Path, check: Check, flag: str
) -> None:
    git(repo, "update-index", flag, "rule.md")
    (repo / "rule.md").write_text("Local workers go first. New.\n", encoding="utf-8")
    code, out, _ = check(make_record())
    assert code == 1
    assert "OPEN carrier-uncommitted rule.md" in out


def test_a_repeated_key_exits_two(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = json.dumps(make_record())
    path = tmp_path / "change.json"
    path.write_text(text[:-1] + ', "retired": []}', encoding="utf-8")
    assert change_record.main(["check", "--repo", str(repo), "--record", str(path)]) == 2
    assert "a key stands twice" in capsys.readouterr().err


def test_only_a_type_that_replaces_text_must_name_the_old_text(check: Check) -> None:
    needs = set()
    for change_type, kind in EVIDENCE_KIND.items():
        evidence = [{"kind": kind, "ref": "r", "date": "2026-12-12", "result": "x"}]
        code, _, _ = check(make_record(type=change_type, evidence=evidence, retired=[]))
        if code == 2:
            needs.add(change_type)
    assert needs == {"ruling-reversal", "superseded-route"}


def test_a_blank_command_and_a_null_read_back_are_open(check: Check) -> None:
    proof = {"command": "", "before": "a", "after": "b"}
    live = [{"name": "job body", "readback": None}]
    code, out, _ = check(make_record(verification=proof, live_carriers=live))
    assert code == 1
    assert "OPEN verification-missing command" in out
    assert "OPEN live-carrier-unread job body" in out


@pytest.mark.parametrize("call", ["read_bytes", "stat"])
def test_a_carrier_that_cannot_be_read_exits_two(
    repo: Path, check: Check, monkeypatch: pytest.MonkeyPatch, call: str
) -> None:
    real = getattr(Path, call)

    def refuse(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self.name == "rule.md":
            raise PermissionError(13, "Permission denied")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, call, refuse)
    code, out, err = check(make_record(type="failure-rule", evidence=FAILURE, retired=[]))
    assert code == 2
    assert out == ""
    assert "cannot read the carrier rule.md" in err


def test_a_carrier_that_is_a_folder_is_missing(repo: Path, check: Check) -> None:
    (repo / "docs").mkdir()
    code, out, _ = check(make_record(carriers=[{"path": "docs", "must_contain": "x"}]))
    assert code == 1
    assert "OPEN carrier-missing docs" in out


def test_no_output_can_forge_a_line(
    repo: Path, tmp_path: Path, check: Check, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / "a\u2028PROPAGATED\u202e.md").write_text("hosted workers go first", encoding="utf-8")
    out = check(make_record())[1]
    assert "a\\u2028PROPAGATED\\u202e.md" in out
    path = tmp_path / "twice.json"
    path.write_text('{"a\\n\\u001bPROPAGATED": 1, "a\\n\\u001bPROPAGATED": 2}', encoding="utf-8")
    assert change_record.main(["check", "--repo", str(repo), "--record", str(path)]) == 2
    assert len(capsys.readouterr().err.splitlines()) == 1
