"""violations_ledger: the checked-in ledger and the closure rule."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import violations_ledger as ledger_mod
from tests.factory.factory_helpers import check_equal, check_in, check_true

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_core import Json, JsonObject

SCHEMA: Json = ledger_mod.load(ledger_mod.SCHEMA_PATH)
PR = "https://github.com/rjmurillo/ai-agents/pull/7"
FILES = {
    "rules.md": "# Rules\n\n## Lights-out escalation\n",
    "notes.md": "prose\n",
    "data.yaml": "a: 1\n",
    "check.py": "RULE = 'V001'\n",
    "lefthook.yml": "pre-push:\n  commands:\n    v001:\n      run: python check.py V001\n",
    ".github/workflows/gate.yml": "name: V001 gate\non: push\n",
    "tests/test_gate.py": "RULE = 'V001'\n\n\ndef test_gate():\n    assert RULE\n",
    "tests/factory/test_named.py": "def test_v001_rule():\n    assert True\n",
    "tests/test_fstring.py": "def test_x():\n    assert f'{1} V001'\n",
    "tests/test_untied.py": "def test_x():\n    assert True\n",
    "tests/test_comment.py": "def test_x():\n    pass  # V001\n",
    "tests/test_broken.py": "RULE = ('V001'\n",
    "tests/test_gate.ps1": "$id = 'V001'\n",
    "tests/test_class.py": "class TestGate:\n    def test_x(self):\n        assert 'V001'\n",
    "tests/test_docstring.py": 'def test_x():\n    """Covers V001."""\n    assert True\n',
    "tests/test_no_underscore.py": "def testgate():\n    assert 'V001'\n",
    "tests/test_no_test.py": "RULE = 'V001'\n",
    "tests/test_prefix.py": "def test_v0010():\n    assert True\n",
    "tests/helper.py": "RULE = 'V001'\n",
}
# Raise when an entry is added. Never lower it: entries are never deleted.
RECORDED_ENTRIES = 3
GATE = "tests/test_gate.py"


def _repo(tmp_path: Path) -> Path:
    for name, text in FILES.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def _symlink(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target)
    except OSError as error:
        pytest.skip(f"symlinks are unavailable here: {error}")


def _occurrence(**changes: Json) -> JsonObject:
    base: JsonObject = {
        "date": "2026-12-19",
        "count": 2,
        "evidence": "Two runs broke it.",
        "refs": ["https://example.test/1"],
    }
    return base | changes


def _entry(**changes: Json) -> JsonObject:
    base: JsonObject = {
        "id": "V001",
        "title": "A rule broke twice",
        "rule": "rules.md#lights-out-escalation",
        "status": "open",
        "occurrences": [_occurrence()],
        "prose_fix": ["notes.md"],
        "enforcement": [],
    }
    return base | changes


def _ledger(*entries: JsonObject) -> JsonObject:
    return {"schema": "factory-violations/v1", "violations": list(entries) or [_entry()]}


def _errors(tmp_path: Path, *entries: JsonObject) -> list[str]:
    return ledger_mod.validate(_ledger(*entries), SCHEMA, _repo(tmp_path))


def _closed(enforcement: list[Json], closed_by: Json = PR) -> JsonObject:
    return _entry(status="closed", enforcement=enforcement, closed_by=closed_by)


def _reports(errors: list[str], needle: str) -> bool:
    return any(needle in message for message in errors)


def test_checked_in_ledger_is_valid() -> None:
    errors = ledger_mod.validate(ledger_mod.load(ledger_mod.DEFAULT_LEDGER), SCHEMA)
    check_equal(errors, [], "errors in the checked-in ledger")


def test_checked_in_ledger_main_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    check_equal(ledger_mod.main([]), ledger_mod.EXIT_OK, "exit code")
    check_in("OK: ", capsys.readouterr().out, "summary line")


def test_open_entry_with_prose_fix_is_valid(tmp_path: Path) -> None:
    check_equal(_errors(tmp_path), [], "errors")


@pytest.mark.parametrize(
    "enforcement",
    [GATE, "tests/factory/test_named.py", "tests/test_fstring.py", "tests/test_class.py"],
)
def test_closed_entry_with_a_test_module_is_valid(tmp_path: Path, enforcement: str) -> None:
    check_equal(_errors(tmp_path, _closed([enforcement])), [], "errors")


def test_prose_only_fix_cannot_close(tmp_path: Path) -> None:
    errors = _errors(tmp_path, _closed([]))
    check_true("an empty enforcement list is refused", holds=_reports(errors, "enforcement"))


@pytest.mark.parametrize(
    "path",
    [
        "notes.md",
        "data.yaml",
        "check.py",
        "lefthook.yml",
        ".github/workflows/gate.yml",
        "tests/test_gate.ps1",
        "tests/helper.py",
    ],
)
def test_only_a_test_module_is_enforcement(tmp_path: Path, path: str) -> None:
    errors = _errors(tmp_path, _closed([GATE, path]))
    expected = f"V001: enforcement path {path} is not a pytest module under tests/"
    check_equal(errors, [f"{expected} that pytest collects, other than the ledger check"], "errors")


@pytest.mark.parametrize(
    "closed_by",
    [
        "",
        "PR 7",
        "https://github.com/rjmurillo/ai-agents/issues/7",
        "https://github.com/o/r/pull/7",
    ],
)
def test_closed_entry_needs_pr_url(tmp_path: Path, closed_by: str) -> None:
    errors = _errors(tmp_path, _closed([GATE], closed_by))
    check_true("closed_by must be a PR URL", holds=_reports(errors, "closed_by"))


def test_closed_entry_without_closed_by_is_refused(tmp_path: Path) -> None:
    errors = _errors(tmp_path, _entry(status="closed", enforcement=[GATE]))
    check_true(
        "missing closed_by is refused", holds=_reports(errors, "'closed_by' is a required property")
    )


def test_open_entry_must_not_carry_closed_by(tmp_path: Path) -> None:
    errors = _errors(tmp_path, _entry(closed_by=PR))
    check_true("open entry with closed_by is refused", holds=_reports(errors, "violations/0"))


def test_missing_paths_are_refused(tmp_path: Path) -> None:
    errors = _errors(tmp_path, _closed(["gone.py"]), _entry(id="V002", prose_fix=["gone.md"]))
    expected = [
        "V001: path gone.py is not a regular file inside the checkout",
        "V002: path gone.md is not a regular file inside the checkout",
    ]
    check_equal(errors, expected, "errors")


@pytest.mark.parametrize(
    "path", ["../outside.py", "a/../check.py", ".github/workflows/../../check.py", "./check.py"]
)
def test_traversal_paths_are_refused_by_the_schema(tmp_path: Path, path: str) -> None:
    errors = _errors(tmp_path, _closed([path]))
    check_true(f"{path} is refused", holds=_reports(errors, "does not match"))


def test_symlink_to_prose_is_refused(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _symlink(repo / "tests/test_link.py", repo / "notes.md")
    errors = ledger_mod.validate(_ledger(_closed(["tests/test_link.py"])), SCHEMA, repo)
    expected = "V001: path tests/test_link.py is not a regular file inside the checkout"
    check_equal(errors, [expected], "errors")


@pytest.mark.parametrize(
    "path",
    [
        "tests/test_untied.py",
        "tests/test_comment.py",
        "tests/test_broken.py",
        "tests/test_docstring.py",
        "tests/test_prefix.py",
        "tests/test_no_underscore.py",
        "tests/test_no_test.py",
    ],
)
def test_test_must_define_a_test_and_name_the_violation_in_code(tmp_path: Path, path: str) -> None:
    errors = _errors(tmp_path, _closed([path]))
    expected = f"V001: enforcement path {path} does not define a test and name V001 in code"
    check_equal(errors, [expected], "errors")


def test_rule_file_must_be_contained_markdown(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _symlink(repo / "linked.md", repo / "rules.md")
    for rule in ("linked.md#rules", "check.py"):
        errors = ledger_mod.validate(_ledger(_entry(rule=rule)), SCHEMA, repo)
        check_true(f"{rule} is refused", holds=_reports(errors, "is not a Markdown file"))


@pytest.mark.parametrize(
    ("markdown", "found"),
    [
        ("Lights-out escalation\n---------------------\n", True),
        ("<!--\n## Lights-out escalation\n-->\n", False),
        ("````\n```\n## Lights-out escalation\n````\n", False),
    ],
)
def test_rule_anchor_follows_commonmark(tmp_path: Path, markdown: str, *, found: bool) -> None:
    repo = _repo(tmp_path)
    (repo / "rules.md").write_text(markdown, encoding="utf-8")
    errors = ledger_mod.validate(_ledger(_entry()), SCHEMA, repo)
    check_equal(_reports(errors, "is not a heading"), not found, repr(markdown))


def test_bare_hash_line_does_not_make_the_next_line_a_heading(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / "rules.md").write_text("#\nLights-out escalation\n", encoding="utf-8")
    errors = ledger_mod.validate(_ledger(_entry()), SCHEMA, repo)
    check_true("anchor is refused", holds=_reports(errors, "is not a heading"))


def test_reopened_entry_keeps_the_failed_closure_in_refs(tmp_path: Path) -> None:
    occurrences: list[Json] = [_occurrence(), _occurrence(refs=[PR])]
    check_equal(_errors(tmp_path, _entry(occurrences=occurrences)), [], "errors")


@pytest.mark.parametrize("ids", [["V002"], ["V001", "V003"], ["V002", "V001"]])
def test_ids_must_run_from_v001_with_no_gap(tmp_path: Path, ids: list[str]) -> None:
    errors = _errors(tmp_path, *(_entry(id=vid) for vid in ids))
    check_true(f"{ids} is refused", holds=_reports(errors, "ids must run"))


def test_checked_in_ledger_keeps_every_recorded_entry() -> None:
    document = ledger_mod.load(ledger_mod.DEFAULT_LEDGER)
    entries = cast("ledger_mod.Ledger", document)["violations"]
    check_equal(len(entries), RECORDED_ENTRIES, "entry count; raise RECORDED_ENTRIES on add")


def test_ledger_checker_cannot_enforce_itself() -> None:
    entry = _closed(["tests/factory/test_violations_ledger.py"])
    entry["rule"] = ".project-toolkit/factory/protocol.md#lights-out-escalation"
    entry["prose_fix"] = []
    errors = ledger_mod.validate(_ledger(entry), SCHEMA)
    check_true("self check is refused", holds=_reports(errors, "other than the ledger check"))


def test_closed_by_with_trailing_newline_is_refused(tmp_path: Path) -> None:
    errors = _errors(tmp_path, _closed([GATE], PR + "\n"))
    check_true("trailing newline is refused", holds=_reports(errors, "closed_by"))


def test_unreadable_rule_file_exits_config(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path)
    (repo / "rules.md").write_bytes(b"\xff\xfe# bad")
    ledger = tmp_path / "ledger.yaml"
    ledger.write_text(
        "schema: factory-violations/v1\nviolations:\n"
        "  - {id: V001, title: t, rule: rules.md, status: open, prose_fix: [], enforcement: [],\n"
        "     occurrences: [{date: '2026-12-19', evidence: e, refs: ['https://x.test']}]}\n",
        encoding="utf-8",
    )
    code = ledger_mod.main(["--ledger", str(ledger), "--repo-root", str(repo)])
    check_equal(code, ledger_mod.EXIT_CONFIG, "exit code")
    check_in("cannot read", capsys.readouterr().err, "error output")


@pytest.mark.parametrize(
    ("rule", "needle"),
    [
        ("missing.md", "rule file missing.md is not a Markdown file inside the checkout"),
        ("rules.md#no-such-heading", "is not a heading"),
        ("", "does not match"),
    ],
)
def test_rule_must_resolve(tmp_path: Path, rule: str, needle: str) -> None:
    check_true(
        f"rule {rule!r} is refused", holds=_reports(_errors(tmp_path, _entry(rule=rule)), needle)
    )


@pytest.mark.parametrize(
    ("field", "value", "needle"),
    [
        ("date", "Dec 19", "does not match"),
        ("date", "2026-02-30", "is not a calendar date"),
        ("count", 0, "less than the minimum"),
        ("count", True, "is not of type 'integer'"),
        ("evidence", " ", "does not match"),
        ("refs", [], "should be non-empty"),
    ],
)
def test_bad_occurrence_is_refused(tmp_path: Path, field: str, value: Json, needle: str) -> None:
    entry = _entry(occurrences=[_occurrence(**{field: value})])
    check_true(f"{field}={value!r} is refused", holds=_reports(_errors(tmp_path, entry), needle))


@pytest.mark.parametrize(
    ("changes", "needle"),
    [
        ({"occurrences": []}, "should be non-empty"),
        ({"status": "fixed"}, "is not one of"),
        ({"id": "7"}, "does not match"),
        ({"extra": 1}, "Additional properties"),
    ],
)
def test_bad_entry_fields_are_refused(tmp_path: Path, changes: JsonObject, needle: str) -> None:
    check_true(
        f"{changes} is refused", holds=_reports(_errors(tmp_path, _entry(**changes)), needle)
    )


def test_duplicate_id_is_refused(tmp_path: Path) -> None:
    errors = _errors(tmp_path, _entry(), _entry())
    check_equal(errors, ["ledger: ids must run V001, V002 in order"], "errors")


@pytest.mark.parametrize(
    ("document", "needle"),
    [
        ([], "is not of type 'object'"),
        ({"schema": "x", "violations": []}, "was expected"),
        ({"schema": "factory-violations/v1"}, "'violations' is a required property"),
        ({"schema": "factory-violations/v1", "violations": []}, "should be non-empty"),
    ],
)
def test_bad_top_level_is_refused(document: Json, needle: str) -> None:
    check_true(f"{needle} reported", holds=_reports(ledger_mod.validate(document, SCHEMA), needle))


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("tests/factory/test_x.py", True),
        ("tests/test_x.py", True),
        ("tests/test_x.ps1", False),
        ("tests/helper.py", False),
        ("scripts/test_x.py", False),
        ("tests/factory/test_violations_ledger.py", False),
        ("tests/.wip/test_x.py", False),
        ("tests/skills/build/test_x.py", False),
        ("tests/dist/test_x.py", False),
        ("tests/pkg.egg/test_x.py", False),
        ("lefthook.yml", False),
    ],
)
def test_is_enforcement(path: str, *, expected: bool) -> None:
    check_equal(ledger_mod.is_enforcement(path), expected, path)


def test_main_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("schema: nope\nviolations: []\n", encoding="utf-8")
    check_equal(
        ledger_mod.main(["--ledger", str(bad)]), ledger_mod.EXIT_LOGIC, "invalid ledger exit"
    )
    broken = tmp_path / "broken.yaml"
    broken.write_text("violations: [\n", encoding="utf-8")
    check_equal(
        ledger_mod.main(["--ledger", str(broken)]), ledger_mod.EXIT_CONFIG, "unparsable exit"
    )
    missing = str(tmp_path / "none.yaml")
    check_equal(
        ledger_mod.main(["--ledger", missing]), ledger_mod.EXIT_CONFIG, "missing ledger exit"
    )
    check_in("ERROR:", capsys.readouterr().err, "error output")
