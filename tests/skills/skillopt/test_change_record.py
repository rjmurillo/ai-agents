"""change_record.py decides whether an instruction change reached every carrier."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "src/claude/skills/skillopt/scripts/change_record.py"
sys.path.insert(0, str(SCRIPT.parent))
try:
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


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    (root / "rule.md").write_text("Local workers go first.\n", encoding="utf-8")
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
    assert out == "PROPAGATED: ruling-reversal, 1 carriers, 1 files swept\n"


def test_a_document_that_states_the_old_rule_is_open(repo: Path, check: Check) -> None:
    (repo / "doc.md").write_text("Intro.\n\nHosted workers go first.\n", encoding="utf-8")
    code, out, _ = check(_record())
    assert code == 1
    assert "OPEN retired-text doc.md:3: hosted workers go first" in out
    assert out.endswith("CHANGED_NOT_PROPAGATED: ruling-reversal, 1 open\n")


@pytest.mark.parametrize(
    "text",
    [
        "Hosted workers\ngo first.",
        "> Hosted workers\n> go first.",
        "# Hosted\n#   workers go first",
    ],
)
def test_a_wrapped_phrase_is_found(repo: Path, check: Check, text: str) -> None:
    (repo / "doc.md").write_text(text, encoding="utf-8")
    assert check(_record())[0] == 1


def test_a_phrase_with_no_ascii_word_is_found(repo: Path, check: Check) -> None:
    (repo / "doc.md").write_text("Zuerst: \u00dcberpr\u00fcfung", encoding="utf-8")
    assert check(_record(retired=["\u00fcberpr\u00fcfung"]))[0] == 1


def test_an_ignored_file_is_not_swept(repo: Path, check: Check) -> None:
    (repo / ".gitignore").write_text("scratch.md\n", encoding="utf-8")
    (repo / "scratch.md").write_text("hosted workers go first", encoding="utf-8")
    assert check(_record())[0] == 0


def test_binary_files_and_links_are_skipped(repo: Path, check: Check) -> None:
    (repo / "blob.bin").write_bytes(b"\0hosted workers go first")
    outside = repo.parent / "outside.md"
    outside.write_text("hosted workers go first", encoding="utf-8")
    (repo / "link.md").symlink_to(outside)
    assert check(_record())[0] == 0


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


def test_an_excluded_hit_is_shown_but_not_open(repo: Path, check: Check) -> None:
    (repo / "tests").mkdir()
    (repo / "tests" / "a.md").write_text("hosted workers go first", encoding="utf-8")
    (repo / "tests-old.md").write_text("hosted workers go first", encoding="utf-8")
    code, out, _ = check(_record(exclude=["tests/"]))
    assert code == 1
    assert "EXCLUDED tests/a.md:1" in out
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
        {"carriers": []},
        {"carriers": [{"path": "/etc/passwd", "must_contain": "x"}]},
        {"carriers": [{"path": "../x.md", "must_contain": "x"}]},
        {"carriers": [{"path": "a\\b.md", "must_contain": "x"}]},
        {"carriers": [{"path": "rule.md", "must_contain": ""}]},
        {"retired": []},
        {"retired": [" "]},
        {"history": [{"path": "log.md", "marker": "old"}]},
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


def test_a_git_timeout_exits_two(check: Check, monkeypatch: pytest.MonkeyPatch) -> None:
    def slow(*args: Any, **kwargs: Any) -> None:
        raise subprocess.TimeoutExpired("git", 1)

    monkeypatch.setattr(change_record.subprocess, "run", slow)
    assert check(_record())[0] == 2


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
