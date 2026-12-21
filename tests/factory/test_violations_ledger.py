"""violations_ledger: the checked-in ledger and the closure rule."""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING, Any

import pytest

from scripts.factory import violations_ledger as ledger_mod
from tests.factory.factory_helpers import check_equal, check_in, check_true

if TYPE_CHECKING:
    from pathlib import Path


def _repo(tmp_path: Path) -> Path:
    (tmp_path / "rules.md").write_text("# Rules\n\n## Lights-out escalation\n", encoding="utf-8")
    (tmp_path / "check.py").write_text("print('ok')\n", encoding="utf-8")
    (tmp_path / "notes.md").write_text("prose\n", encoding="utf-8")
    (tmp_path / ".github/workflows").mkdir(parents=True)
    (tmp_path / ".github/workflows/gate.yml").write_text("on: push\n", encoding="utf-8")
    (tmp_path / "data.yaml").write_text("a: 1\n", encoding="utf-8")
    return tmp_path


def _ledger(**changes: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": "V001",
        "title": "A rule broke twice",
        "rule": "rules.md#lights-out-escalation",
        "status": "open",
        "occurrences": [
            {
                "date": "2026-12-19",
                "count": 2,
                "evidence": "Two runs broke it.",
                "refs": ["https://example.test/1"],
            },
        ],
        "prose_fix": ["notes.md"],
        "enforcement": [],
    }
    entry.update(changes)
    return {"schema": ledger_mod.SCHEMA, "violations": [entry]}


def _closed(
    enforcement: list[str], closed_by: object = "https://github.com/o/r/pull/7"
) -> dict[str, Any]:
    return _ledger(status="closed", enforcement=enforcement, closed_by=closed_by)


def test_checked_in_ledger_is_valid() -> None:
    errors = ledger_mod.validate(ledger_mod.load(ledger_mod.DEFAULT_LEDGER))
    check_equal(errors, [], "errors in the checked-in ledger")


def test_checked_in_ledger_main_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    check_equal(ledger_mod.main([]), ledger_mod.EXIT_OK, "exit code")
    check_in("OK: ", capsys.readouterr().out, "summary line")


def test_open_entry_with_prose_fix_is_valid(tmp_path: Path) -> None:
    check_equal(ledger_mod.validate(_ledger(), _repo(tmp_path)), [], "errors")


@pytest.mark.parametrize("enforcement", [["check.py"], [".github/workflows/gate.yml"]])
def test_closed_entry_with_executable_check_is_valid(
    tmp_path: Path, enforcement: list[str]
) -> None:
    check_equal(ledger_mod.validate(_closed(enforcement), _repo(tmp_path)), [], "errors")


def test_prose_only_fix_cannot_close(tmp_path: Path) -> None:
    errors = ledger_mod.validate(_closed([]), _repo(tmp_path))
    check_true(
        "an empty enforcement list is refused",
        holds=any("needs at least one executable check" in e for e in errors),
    )


@pytest.mark.parametrize("prose", ["notes.md", "data.yaml"])
def test_prose_or_data_path_is_not_enforcement(tmp_path: Path, prose: str) -> None:
    errors = ledger_mod.validate(_closed(["check.py", prose]), _repo(tmp_path))
    check_true(
        f"{prose} is refused as enforcement", holds=any("prose or data" in e for e in errors)
    )


@pytest.mark.parametrize("closed_by", [None, "", "PR 7", "https://github.com/o/r/issues/7"])
def test_closed_entry_needs_pr_url(tmp_path: Path, closed_by: object) -> None:
    errors = ledger_mod.validate(_closed(["check.py"], closed_by), _repo(tmp_path))
    check_true(
        "closed_by must be a PR URL", holds=any("closed_by set to the PR URL" in e for e in errors)
    )


def test_open_entry_must_not_carry_closed_by(tmp_path: Path) -> None:
    errors = ledger_mod.validate(
        _ledger(closed_by="https://github.com/o/r/pull/7"), _repo(tmp_path)
    )
    check_true(
        "open entry with closed_by is refused",
        holds=any("must not carry closed_by" in e for e in errors),
    )


def test_missing_enforcement_path_is_refused(tmp_path: Path) -> None:
    errors = ledger_mod.validate(_closed(["gone.py"]), _repo(tmp_path))
    check_true(
        "a missing check file is refused", holds=any("gone.py does not exist" in e for e in errors)
    )


@pytest.mark.parametrize(
    ("rule", "needle"),
    [
        ("missing.md", "does not exist"),
        ("rules.md#no-such-heading", "is not a heading"),
        ("", "must name"),
    ],
)
def test_rule_must_resolve(tmp_path: Path, rule: str, needle: str) -> None:
    errors = ledger_mod.validate(_ledger(rule=rule), _repo(tmp_path))
    check_true(f"rule {rule!r} is refused", holds=any(needle in e for e in errors))


@pytest.mark.parametrize(
    ("field", "value", "needle"),
    [
        ("date", "Dec 19", "ISO date"),
        ("count", 0, "positive integer"),
        ("count", True, "positive integer"),
        ("evidence", " ", "evidence must be"),
        ("refs", [], "refs must list"),
    ],
)
def test_bad_occurrence_is_refused(tmp_path: Path, field: str, value: object, needle: str) -> None:
    ledger = _ledger()
    ledger["violations"][0]["occurrences"][0][field] = value
    errors = ledger_mod.validate(ledger, _repo(tmp_path))
    check_true(f"{field}={value!r} is refused", holds=any(needle in e for e in errors))


def test_empty_occurrences_and_bad_status_and_id(tmp_path: Path) -> None:
    errors = ledger_mod.validate(_ledger(occurrences=[], status="fixed", id="7"), _repo(tmp_path))
    for needle in ("occurrences must be", "status must be", "id must match"):
        check_true(f"{needle} reported", holds=any(needle in e for e in errors))


def test_duplicate_id_is_refused(tmp_path: Path) -> None:
    ledger = _ledger()
    ledger["violations"].append(copy.deepcopy(ledger["violations"][0]))
    errors = ledger_mod.validate(ledger, _repo(tmp_path))
    check_true("duplicate id reported", holds=any("duplicate id" in e for e in errors))


@pytest.mark.parametrize(
    ("ledger", "needle"),
    [
        ([], "top level"),
        ({"schema": "x", "violations": []}, "schema must be"),
        ({"schema": ledger_mod.SCHEMA}, "must be a list"),
    ],
)
def test_bad_top_level_is_refused(ledger: object, needle: str) -> None:
    errors = ledger_mod.validate(ledger)
    check_true(f"{needle} reported", holds=any(needle in e for e in errors))


def test_main_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("schema: nope\nviolations: []\n", encoding="utf-8")
    check_equal(
        ledger_mod.main(["--ledger", str(bad)]), ledger_mod.EXIT_LOGIC, "invalid ledger exit"
    )
    broken = tmp_path / "broken.yaml"
    broken.write_text("violations: [\n", encoding="utf-8")
    check_equal(
        ledger_mod.main(["--ledger", str(broken)]), ledger_mod.EXIT_CONFIG, "unparsable ledger exit"
    )
    check_equal(
        ledger_mod.main(["--ledger", str(tmp_path / "none.yaml")]),
        ledger_mod.EXIT_CONFIG,
        "missing ledger exit",
    )
    check_in("ERROR:", capsys.readouterr().err, "error output")
