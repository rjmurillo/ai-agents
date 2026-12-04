"""Behavior of scripts/ci/assertion_quality_ratchet.py."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from scripts.ci import assertion_quality_ratchet as ratchet

REPO_ROOT = Path(__file__).resolve().parents[2]


def _offenders(source: str) -> dict[str, list[str]]:
    found = ratchet.scan_source(textwrap.dedent(source))
    return {rule: [name for _, name in items] for rule, items in found.items()}


@pytest.mark.parametrize(
    ("source", "rule", "expected"),
    [
        ("def test_a():\n    run()\n", ratchet.NO_ASSERTION, ["test_a"]),
        ("def test_a():\n    assert run() == 1\n", ratchet.NO_ASSERTION, []),
        (
            "def test_a():\n    with pytest.raises(ValueError):\n        run()\n",
            ratchet.NO_ASSERTION,
            [],
        ),
        ("def test_a():\n    check_state(run())\n", ratchet.NO_ASSERTION, []),
        ("def test_a():\n    subprocess.check_output(['x'])\n", ratchet.NO_ASSERTION, ["test_a"]),
        ("def test_a():\n    pytest.fail('x')\n", ratchet.NO_ASSERTION, []),
        ("def helper():\n    run()\n", ratchet.NO_ASSERTION, []),
        ("def test_a():\n    assert True\n", ratchet.LITERAL_ASSERTION, ["test_a"]),
        ("def test_a():\n    assert 'x' in ('x', 'y')\n", ratchet.LITERAL_ASSERTION, ["test_a"]),
        ("def test_a():\n    assert not None\n", ratchet.LITERAL_ASSERTION, ["test_a"]),
        ("def test_a():\n    assert 1 + 1 == 2\n", ratchet.LITERAL_ASSERTION, ["test_a"]),
        ("class Helper:\n    def test_a(self):\n        run()\n", ratchet.NO_ASSERTION, []),
        ("def test_a():\n    assert run() == 'x'\n", ratchet.LITERAL_ASSERTION, []),
        (
            "def test_a(m):\n    run(m)\n    m.assert_called_once_with(1)\n",
            ratchet.MOCK_CALL_ONLY,
            ["test_a"],
        ),
        (
            "def test_a(m):\n    assert run(m) == 2\n    m.assert_called_once_with(1)\n",
            ratchet.MOCK_CALL_ONLY,
            [],
        ),
        (
            "def test_a(m):\n    m.assert_called()\n    assert_state(m)\n",
            ratchet.MOCK_CALL_ONLY,
            [],
        ),
    ],
    ids=[
        "bare-call",
        "assert-statement",
        "raises-context",
        "assertion-helper",
        "subprocess-check-output-is-not-an-assertion",
        "pytest-fail",
        "non-test-function",
        "assert-true",
        "literal-membership",
        "literal-unary",
        "literal-arithmetic",
        "helper-class-is-not-walked",
        "real-comparison",
        "only-mock-call",
        "mock-call-and-assert",
        "mock-call-and-helper",
    ],
)
def test_each_rule_flags_only_its_shape(source: str, rule: str, expected: list[str]) -> None:
    assert _offenders(source)[rule] == expected


def test_a_copy_in_the_same_scope_is_a_duplicate() -> None:
    source = """
    def test_a():
        assert run() == 1

    def test_b():
        assert run() == 1
    """
    assert _offenders(source)[ratchet.DUPLICATE_BODY] == ["test_b (copy of test_a)"]


def test_a_copy_that_differs_only_in_its_docstring_is_a_duplicate() -> None:
    source = """
    def test_a():
        \"\"\"The empty case.\"\"\"
        assert run("") == 1

    def test_b():
        \"\"\"The None case.\"\"\"
        assert run("") == 1
    """
    assert _offenders(source)[ratchet.DUPLICATE_BODY] == ["test_b (copy of test_a)"]


def test_the_same_body_in_two_classes_is_not_a_duplicate() -> None:
    source = """
    class TestA:
        value = 1
        def test_x(self):
            assert self.value

    class TestB:
        value = 0
        def test_x(self):
            assert self.value
    """
    assert _offenders(source)[ratchet.DUPLICATE_BODY] == []


@pytest.mark.parametrize(
    "second",
    [
        "@pytest.mark.parametrize('v', [2])\ndef test_b(v):\n    assert run() == 1\n",
        "def test_b(tmp_path):\n    assert run() == 1\n",
        "def test_b():\n    assert run() == 2\n",
    ],
    ids=["other-decorator", "other-fixture", "other-body"],
)
def test_a_test_with_other_inputs_is_not_a_duplicate(second: str) -> None:
    source = "def test_a():\n    assert run() == 1\n\n" + second
    assert _offenders(source)[ratchet.DUPLICATE_BODY] == []


def _tracked_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, files: dict[str, str]) -> Path:
    """Write ``files`` and report the ones under tests/ as the tracked test modules.

    Returns:
        The repository root to scan.
    """
    for rel, text in files.items():
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    tracked = [rel for rel in files if rel.startswith("tests/")]
    monkeypatch.setattr(ratchet, "tracked_files", lambda _root, _globs, **_options: tracked)
    return tmp_path


def test_current_count_sums_each_rule_over_the_tracked_modules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _tracked_repo(
        tmp_path,
        monkeypatch,
        {
            "tests/test_x.py": "def test_a():\n    run()\n",
            "tests/sub/test_y.py": "def test_b():\n    assert True\n",
            "scripts/test_helpers.py": "def test_c():\n    run()\n",
        },
    )
    assert ratchet.current_count(repo) == {
        ratchet.NO_ASSERTION: 1,
        ratchet.LITERAL_ASSERTION: 1,
        ratchet.MOCK_CALL_ONLY: 0,
        ratchet.DUPLICATE_BODY: 0,
    }


def test_an_unparsable_module_returns_none_not_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _tracked_repo(tmp_path, monkeypatch, {"tests/test_bad.py": "def test_a(:\n"})
    assert ratchet.current_count(repo) is None


def test_a_failed_git_listing_returns_none_not_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ratchet, "tracked_files", lambda _root, _globs, **_options: None)

    assert ratchet.current_count(REPO_ROOT) is None


def test_main_exits_external_when_a_test_module_cannot_be_parsed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _tracked_repo(tmp_path, monkeypatch, {"tests/test_bad.py": "def test_a(:\n"})

    assert ratchet.main(["--report", "--repo-root", str(repo)]) == ratchet.EXIT_EXTERNAL


def test_an_empty_listing_returns_none_not_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ratchet, "tracked_files", lambda _root, _globs, **_options: [])

    assert ratchet.current_count(REPO_ROOT) is None


def test_the_lister_puts_changed_files_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _tracked_repo(
        tmp_path,
        monkeypatch,
        {
            "tests/test_a.py": "def test_x():\n    run()\n",
            "tests/test_b.py": "def test_y():\n    run()\n",
        },
    )

    lines = ratchet.list_violations(repo, frozenset({"tests/test_b.py"}))

    assert lines == [
        "test-no-assertion tests/test_b.py:1:test_y",
        "test-no-assertion tests/test_a.py:1:test_x",
    ]


def test_a_moved_offender_keeps_its_identity() -> None:
    before = ratchet.violation_identity("test-no-assertion tests/test_a.py:10:TestA.test_x")
    after = ratchet.violation_identity("test-no-assertion tests/test_a.py:42:TestA.test_x")

    assert before == after == "test-no-assertion tests/test_a.py:TestA.test_x"
