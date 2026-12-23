"""violations_ledger: the checked-in ledger and the closure rule."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import violations_ledger as ledger_mod
from tests.build_scripts.orphan_test_helpers import symlink_or_skip
from tests.factory.factory_helpers import check_equal, check_in, check_true

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_core import Json, JsonObject

SCHEMA: Json = ledger_mod.load(ledger_mod.SCHEMA_PATH)
PR = "https://github.com/rjmurillo/ai-agents/pull/7"
RECEIPT = "https://github.com/o/r/actions/runs/23"
HEAD_SHA = "a" * 40
GATE = "tests/test_gate.py"
# Raise when an entry is added. Never lower it: entries are never deleted.
RECORDED_ENTRIES = 3
FILES = {
    "rules.md": (
        "# Rules\n\n## Lights-out escalation\n\nLights-out escalation\n---------------------\n"
    ),
    "notes.md": "prose\n",
    "data.yaml": "a: 1\n",
    "check.py": "RULE = 'V001'\n",
    "lefthook.yml": "pre-push:\n  commands:\n    v001:\n      run: python check.py V001\n",
    ".pre-commit-config.yaml": "repos: []  # V001\n",
    ".github/workflows/gate.yml": "name: V001 gate\non: push\n",
    GATE: "RULE = 'V001'\n\n\ndef test_gate():\n    assert RULE\n",
    "tests/factory/test_named.py": "def test_v001_rule():\n    assert True\n",
    "tests/test_fstring.py": "def test_x():\n    assert f'{1} V001'\n",
    "tests/test_class.py": "class TestGate:\n    def test_x(self):\n        assert 'V001'\n",
    "tests/test_untied.py": "def test_x():\n    assert True\n",
    "tests/test_comment.py": "def test_x():\n    pass  # V001\n",
    "tests/test_docstring.py": 'def test_x():\n    """Covers V001."""\n    assert True\n',
    "tests/test_broken.py": "RULE = ('V001'\n",
    "tests/test_prefix.py": "def test_v0010():\n    assert True\n",
    "tests/test_no_underscore.py": "def testgate():\n    assert 'V001'\n",
    "tests/test_no_test.py": "RULE = 'V001'\n",
    "tests/test_bare_class.py": "class TestGate:\n    X = 'V001'\n",
    "tests/test_plain_class.py": "class Gate:\n    def test_x(self):\n        assert 'V001'\n",
    "tests/test_init_class.py": (
        "class TestGate:\n    def __init__(self):\n        pass\n\n    def test_v001(self):\n"
        "        pass\n"
    ),
    "tests/test_dev.py": "def test_x():\n    assert 'DEV001'\n",
    "tests/test_fixture.py": "import pytest\n\n\n@pytest.fixture\ndef test_v001():\n    return 1\n",
    "tests/test_off.py": "__test__ = False\n\n\ndef test_v001():\n    pass\n",
    "tests/test_off_class.py": (
        "class TestGate:\n    __test__ = False\n\n    def test_v001(self):\n        pass\n"
    ),
    "tests/test_fixture_call.py": (
        "import pytest\n\n\n@pytest.fixture(scope='module')\ndef test_v001():\n    return 1\n"
    ),
    "tests/test_off_base.py": (
        "class TestBase:\n    __test__ = False\n\n\nclass TestGate(TestBase):\n"
        "    def test_v001(self):\n        pass\n"
    ),
    "tests/test_off_none.py": "__test__ = None\n\n\ndef test_v001():\n    pass\n",
    "tests/test_off_annotated.py": "__test__: bool = False\n\n\ndef test_v001():\n    pass\n",
    "tests/test_fake_testcase.py": (
        "class BaseTestCase:\n    pass\n\n\nclass Gate(BaseTestCase):\n"
        "    def test_v001(self):\n        pass\n"
    ),
    "tests/test_unittest_no_test.py": (
        "import unittest\n\n\nclass Gate(unittest.TestCase):\n    def check_v001(self):\n"
        "        pass\n"
    ),
    "tests/test_unittest_off.py": (
        "import unittest\n\n\nclass Gate(unittest.TestCase):\n    __test__ = False\n\n"
        "    def test_v001(self):\n        pass\n"
    ),
    "tests/test_unittest_local_base.py": (
        "import unittest\n\n\nclass Base(unittest.TestCase):\n    pass\n\n\n"
        "class Gate(Base):\n    def test_v001(self):\n        pass\n"
    ),
    "tests/test_on.py": "__test__ = True\n\n\ndef test_v001():\n    pass\n",
    "tests/test_on_annotated.py": "__test__: bool = True\n\n\ndef test_v001():\n    pass\n",
    "tests/test_on_bare.py": "__test__: bool\n\n\ndef test_v001():\n    pass\n",
    "tests/test_on_bare_class.py": (
        "class TestGate:\n    __test__: bool\n\n    def test_v001(self):\n        pass\n"
    ),
    "tests/test_on_again.py": (
        "class Base:\n    __test__ = False\n\n\nclass TestGate(Base):\n    __test__ = True\n\n"
        "    def test_v001(self):\n        pass\n"
    ),
    "tests/test_unittest.py": (
        "import unittest\n\n\nclass Gate(unittest.TestCase):\n    def test_v001(self):\n"
        "        pass\n"
    ),
    "tests/test_new_class.py": (
        "class TestGate:\n    def __new__(cls):\n        pass\n\n    def test_v001(self):\n"
        "        pass\n"
    ),
    "tests/test_.py": "def test_x():\n    assert 'V001'\n",
    "tests/test_gate.ps1": "$id = 'V001'\n",
    "tests/helper.py": "RULE = 'V001'\n",
}


def _repo(tmp_path: Path) -> Path:
    for name, text in FILES.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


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
        "structural_fix": "Gate the action on the rule.",
        "verification": "Replay the blocked and allowed paths.",
        "prose_fix": ["notes.md"],
        "enforcement": [],
    }
    return base | changes


def _ledger(*entries: JsonObject) -> JsonObject:
    return {"schema": "factory-violations/v1", "violations": list(entries) or [_entry()]}


def _errors(tmp_path: Path, *entries: JsonObject) -> list[str]:
    return ledger_mod.validate(_ledger(*entries), SCHEMA, _repo(tmp_path))


def _closed(enforcement: list[Json], closed_by: Json = PR) -> JsonObject:
    return _entry(
        status="closed",
        enforcement=enforcement,
        closed_by=closed_by,
        closure_evidence={"head_sha": HEAD_SHA, "run": RECEIPT, "result": "passed"},
    )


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
    [
        GATE,
        "tests/factory/test_named.py",
        "tests/test_fstring.py",
        "tests/test_class.py",
        "tests/test_.py",
        "tests/test_unittest.py",
        "tests/test_unittest_local_base.py",
        "tests/test_on.py",
        "tests/test_on_annotated.py",
        "tests/test_on_again.py",
        "tests/test_on_bare.py",
        "tests/test_on_bare_class.py",
    ],
)
def test_closed_entry_with_check_and_receipt_has_valid_structure(
    tmp_path: Path, enforcement: str
) -> None:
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
        ".pre-commit-config.yaml",
        ".github/workflows/gate.yml",
        "tests/test_gate.ps1",
        "tests/helper.py",
    ],
)
def test_only_a_test_module_is_enforcement(tmp_path: Path, path: str) -> None:
    errors = _errors(tmp_path, _closed([GATE, path]))
    expected = f"V001: enforcement path {path} is not a pytest module under tests/"
    check_equal(errors, [f"{expected} that pytest collects, other than the ledger tests"], "errors")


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


def test_closed_entry_needs_a_proof_receipt(tmp_path: Path) -> None:
    entry = _closed([GATE])
    del entry["closure_evidence"]
    errors = _errors(tmp_path, entry)
    check_true("missing evidence is refused", holds=_reports(errors, "closure_evidence"))


@pytest.mark.parametrize(
    "run",
    [
        "https://github.com/o/r/actions/runs/23/attempts/2",
        "https://github.com/o/r/pull/7#discussion_r123",
    ],
)
def test_closed_entry_accepts_specific_check_evidence(tmp_path: Path, run: str) -> None:
    entry = _closed([GATE])
    entry["closure_evidence"] = {"head_sha": HEAD_SHA, "run": run, "result": "passed"}
    check_equal(_errors(tmp_path, entry), [], "errors")


@pytest.mark.parametrize(
    ("field", "value"),
    [("run", "https://github.com/o/r/issues/7"), ("head_sha", "abc"), ("result", "failed")],
)
def test_closed_entry_needs_a_passing_run_on_a_full_sha(
    tmp_path: Path, field: str, value: str
) -> None:
    entry = _closed([GATE])
    evidence: JsonObject = {"head_sha": HEAD_SHA, "run": RECEIPT, "result": "passed"}
    evidence[field] = value
    entry["closure_evidence"] = evidence
    errors = _errors(tmp_path, entry)
    check_true(
        "incomplete run proof is refused", holds=_reports(errors, f"closure_evidence/{field}")
    )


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
    symlink_or_skip(repo / "tests/test_link.py", repo / "notes.md")
    errors = ledger_mod.validate(_ledger(_closed(["tests/test_link.py"])), SCHEMA, repo)
    expected = "V001: path tests/test_link.py is not a regular file inside the checkout"
    check_equal(errors, [expected], "errors")


@pytest.mark.parametrize(
    "path",
    [
        "tests/test_untied.py",
        "tests/test_comment.py",
        "tests/test_docstring.py",
        "tests/test_broken.py",
        "tests/test_prefix.py",
        "tests/test_no_underscore.py",
        "tests/test_no_test.py",
        "tests/test_bare_class.py",
        "tests/test_plain_class.py",
        "tests/test_init_class.py",
        "tests/test_dev.py",
        "tests/test_new_class.py",
        "tests/test_fixture.py",
        "tests/test_off.py",
        "tests/test_off_class.py",
        "tests/test_fixture_call.py",
        "tests/test_off_base.py",
        "tests/test_off_none.py",
        "tests/test_off_annotated.py",
        "tests/test_fake_testcase.py",
        "tests/test_unittest_no_test.py",
        "tests/test_unittest_off.py",
    ],
)
def test_test_must_define_a_test_and_name_the_violation_in_code(tmp_path: Path, path: str) -> None:
    errors = _errors(tmp_path, _closed([path]))
    expected = f"V001: enforcement path {path} does not define a test and name V001 in code"
    check_equal(errors, [expected], "errors")


@pytest.mark.parametrize(
    ("markdown", "found"),
    [
        ("<!--\n## Lights-out escalation\n-->\n", False),
        ("<!--\n## Lights-out escalation\n", False),
        ("  <!--\n## Lights-out escalation\n-->\n", False),
        ("  <!--\n## Lights-out escalation\n", False),
        ("Intro\x0cmore\n## Lights-out escalation\n<!-- c -->\n", True),
        ("Intro\r\n\r\n<!-- c -->\r\n## Lights-out escalation\r\n", True),
        ("```\n<!--\n```\n\n## Lights-out escalation\n\n```\n-->\n```\n", True),
        ("Text\n\n<!-- note -->\n## Lights-out escalation\n", True),
    ],
)
def test_html_comments_hide_headings_as_commonmark_reads_them(
    tmp_path: Path, markdown: str, *, found: bool
) -> None:
    repo = _repo(tmp_path)
    (repo / "rules.md").write_text(markdown, encoding="utf-8")
    errors = ledger_mod.validate(_ledger(_entry()), SCHEMA, repo)
    check_equal(_reports(errors, "is not a heading"), not found, repr(markdown))


@pytest.mark.parametrize("ids", [["V002"], ["V001", "V003"], ["V002", "V001"]])
def test_ids_must_run_from_v001_with_no_gap(tmp_path: Path, ids: list[str]) -> None:
    errors = _errors(tmp_path, *(_entry(id=vid, friction_key=f"k:{vid.lower()}") for vid in ids))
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
    check_true("self check is refused", holds=_reports(errors, "other than the ledger tests"))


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
        "     structural_fix: gate, verification: replay,\n"
        "     occurrences: [{date: '2026-12-19', evidence: e, refs: ['https://x.test']}]}\n",
        encoding="utf-8",
    )
    code = ledger_mod.main(["--ledger", str(ledger), "--repo-root", str(repo)])
    check_equal(code, ledger_mod.EXIT_CONFIG, "exit code")
    check_in("cannot check files cited", capsys.readouterr().err, "error output")


@pytest.mark.parametrize(
    ("rule", "needle"),
    [
        ("missing.md", "rule file missing.md is not a regular file"),
        ("rules.md#no-such-heading", "is not a heading"),
        ("", "does not match"),
    ],
)
def test_rule_must_resolve(tmp_path: Path, rule: str, needle: str) -> None:
    check_true(
        f"rule {rule!r} is refused", holds=_reports(_errors(tmp_path, _entry(rule=rule)), needle)
    )


def test_rule_accepts_a_numbered_anchor_on_a_repeated_heading(tmp_path: Path) -> None:
    entry = _entry(rule="rules.md#lights-out-escalation-1")
    check_equal(_errors(tmp_path, entry), [], "errors")


@pytest.mark.parametrize(
    ("field", "value", "needle"),
    [
        ("date", "Dec 19", "does not match"),
        ("date", "2026-02-30", "is not a calendar date"),
        ("count", 0, "less than the minimum"),
        ("count", True, "is not of type 'integer'"),
        ("evidence", " ", "does not match"),
        ("refs", [], "should be non-empty"),
        ("refs", ["https://"], "does not match"),
        ("refs", ["https:// example.test/1"], "does not match"),
        ("refs", ["https:///no-host"], "does not match"),
        ("refs", ["https://:443/no-host"], "does not match"),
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
        ({"id": "V\uff11\uff12\uff13"}, "does not match"),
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


def test_duplicate_friction_key_is_refused(tmp_path: Path) -> None:
    key = "test:repeated"
    errors = _errors(tmp_path, _entry(friction_key=key), _entry(id="V002", friction_key=key))
    check_equal(errors, [f"{key}: duplicate friction_key"], "errors")


def test_duplicate_yaml_mapping_key_is_refused(tmp_path: Path) -> None:
    source = tmp_path / "ledger.yaml"
    source.write_text("violations: []\nviolations: []\n", encoding="utf-8")
    with pytest.raises(ledger_mod.LedgerError, match="duplicate key") as caught:
        ledger_mod.read_entries(source)
    check_equal(caught.value.code, ledger_mod.EXIT_CONFIG, "exit code")


@pytest.mark.parametrize("invalid_schema", [[], {"$ref": "#/$defs/missing"}])
def test_invalid_schema_is_a_config_error(
    monkeypatch: pytest.MonkeyPatch,
    invalid_schema: Json,
) -> None:
    load = ledger_mod.load

    def read_with_bad_schema(path: Path) -> Json:
        return invalid_schema if path == ledger_mod.SCHEMA_PATH else load(path)

    monkeypatch.setattr(ledger_mod, "load", read_with_bad_schema)
    with pytest.raises(
        ledger_mod.LedgerError, match="cannot read factory violations schema"
    ) as caught:
        ledger_mod.read_entries()
    check_equal(caught.value.code, ledger_mod.EXIT_CONFIG, "exit code")


def test_default_ledger_refuses_a_symlink(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "violations.yaml"
    target = tmp_path / "notes.yaml"
    target.write_text("violations: []\n", encoding="utf-8")
    symlink_or_skip(source, target)
    monkeypatch.setattr(ledger_mod, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(ledger_mod, "DEFAULT_LEDGER", source)
    with pytest.raises(ledger_mod.LedgerError, match="regular file within the checkout") as caught:
        ledger_mod.read_entries(source)
    check_equal(caught.value.code, ledger_mod.EXIT_CONFIG, "exit code")


@pytest.mark.parametrize(
    ("document", "needle"),
    [
        ([], "is not of type 'object'"),
        ({"schema": "x", "violations": []}, "was expected"),
        ({"schema": "factory-violations/v1"}, "'violations' is a required property"),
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
        ("lefthook.yml", False),
        ("tests/factory/test_violations_ledger.py", False),
        ("tests/factory/test_violations_replay.py", False),
        ("tests/.wip/test_x.py", False),
        ("tests/skills/build/test_x.py", False),
        ("tests/dist/test_x.py", False),
        ("tests/pkg.egg/test_x.py", False),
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
