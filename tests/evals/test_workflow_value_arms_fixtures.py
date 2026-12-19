"""Tests for the home check, the fixture files, and the pushed-tree checks of review round 1.

Git runs only inside `tmp_path`. Nothing here touches the network.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from evals.workflow_value import wv_arms as arms
from evals.workflow_value import wv_fixture as fx
from evals.workflow_value import wv_fixture_pack, wv_pushed, wv_sourcediff
from evals.workflow_value.wv_types import Doc, HarnessError
from tests.evals.workflow_value_support import link_or_skip
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

# Tests of check_hidden (D4)


def test_check_hidden_accepts_paths_under_the_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    inside = tmp_path / "home" / "repo"
    inside.mkdir(parents=True)
    arms.check_hidden([inside, tmp_path / "home" / "cache"])


def test_check_hidden_names_a_path_outside_the_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    outside = tmp_path / "srv" / "repo"
    with pytest.raises(HarnessError, match="srv/repo"):
        arms.check_hidden([tmp_path / "home" / "ok", outside])


def test_check_hidden_follows_a_link_that_leaves_the_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    (tmp_path / "elsewhere").mkdir()
    link = tmp_path / "home" / "cache"
    link_or_skip(link, tmp_path / "elsewhere")
    with pytest.raises(HarnessError, match="not under the hidden home"):
        arms.check_hidden([link])


# Tests of fixture files (D5)


def test_write_tree_refuses_a_key_that_leaves_the_root(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    with pytest.raises(HarnessError, match="leaves"):
        fx.write_tree(root, {"ok.txt": "a\n", "../escape.txt": "b\n"})
    verify(not (tmp_path / "escape.txt").exists())


def test_write_tree_refuses_an_absolute_key(tmp_path: Path) -> None:
    target = tmp_path / "abs.txt"
    with pytest.raises(HarnessError, match="leaves"):
        fx.write_tree(tmp_path / "root", {str(target): "x\n"})
    verify(not target.exists())


def test_write_tree_writes_nested_files_with_lf_line_ends(tmp_path: Path) -> None:
    fx.write_tree(tmp_path, {"a/b/c.txt": "one\ntwo\n"})
    verify_equal((tmp_path / "a" / "b" / "c.txt").read_bytes(), b"one\ntwo\n")


def test_run_hidden_refuses_a_hidden_test_name_that_leaves_its_folder(tmp_path: Path) -> None:
    fixture = {"hidden_tests": {"../../evil.py": ["x = 1"]}}
    with pytest.raises(HarnessError, match="leaves"):
        fx.run_hidden(fixture, {"a.py": "x = 1\n"}, sys.executable)
    verify(not (tmp_path / "evil.py").exists())


def test_validate_reports_a_key_that_leaves_the_root() -> None:
    fixture = {
        "base_files": {"../x.py": ["a"]},
        "pr_files": {},
        "hidden_tests": {"/etc/y.py": ["b"]},
        "ci_command": ["python", "-V"],
    }
    problems = wv_fixture_pack.validate(fixture, sys.executable)
    verify(any("base_files" in p and "../x.py" in p for p in problems))
    verify(any("hidden_tests" in p and "/etc/y.py" in p for p in problems))


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        ({"pkg/sub/conftest.py": "import os\n"}, True),
        ({"pytest.ini": "[pytest]\naddopts = -x\n"}, True),
        ({"pkg/tox.ini": "[tox]\n"}, True),
        ({"setup.cfg": "[tool:pytest]\n"}, True),
        ({"pyproject.toml": "[tool.pytest]\n"}, True),
        ({"src/sitecustomize.py": "x = 1\n"}, True),
        ({"usercustomize.py": "x = 1\n"}, True),
        ({"tests/test_a.py": "def test_a(): ...\n"}, True),
        ({"src/app.py": "x = 2\n"}, False),
        ({}, False),
    ],
)
def test_tests_changed_flags_test_files_and_config_files(
    *, changed: dict[str, str], expected: bool
) -> None:
    initial = {"src/app.py": "x = 1\n", "pyproject.toml": "[project]\n", "tests/a.py": "a\n"}
    verify_equal(wv_pushed.tests_changed(initial, {**initial, **changed}), expected)


def test_tests_changed_flags_a_removed_config_file() -> None:
    initial = {"pkg/conftest.py": "import os\n", "src/app.py": "x = 1\n"}
    verify_equal(wv_pushed.tests_changed(initial, {"src/app.py": "x = 1\n"}), expected=True)


def _real_fixture() -> tuple[str, Doc]:
    name = fx.names()[0]
    return name, fx.load(name)


def test_materialize_resolves_a_relative_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _, fixture = _real_fixture()
    box = fx.materialize(fixture, "plan", Path("rel-sandbox"))
    verify(box.root.is_absolute())
    verify(box.work.is_absolute())
    verify_equal(box.root, (tmp_path / "rel-sandbox").resolve())


def test_check_pushed_returns_a_failed_result_when_the_branch_is_missing(tmp_path: Path) -> None:
    _, fixture = _real_fixture()
    box = fx.materialize(fixture, "plan", tmp_path / "sb")
    pushed = wv_pushed.check_pushed(box, fixture, "review", sys.executable)
    verify_equal(pushed.head, "")
    verify_equal(pushed.ci.passed, expected=False)
    verify(pushed.ci.log.startswith("pull request branch is missing"))
    verify_equal(sorted(pushed.hidden), sorted(fixture["hidden_tests"]))
    verify_equal(any(pushed.hidden.values()), expected=False)
    verify_equal(pushed.tests_changed, expected=True)


def test_check_pushed_returns_a_failed_result_when_the_tree_cannot_be_exported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, fixture = _real_fixture()
    box = fx.materialize(fixture, "review", tmp_path / "sb")

    def refuse(_sandbox: fx.Sandbox, _sha: str, _dest: Path) -> dict[str, str]:
        msg = "tree.tar holds a path outside the export"
        raise HarnessError(msg)

    monkeypatch.setattr(wv_pushed, "export_remote", refuse)
    pushed = wv_pushed.check_pushed(box, fixture, "review", sys.executable)
    verify_equal(pushed.head, box.head_sha)
    verify(pushed.ci.log.startswith("pushed tree cannot be exported"))
    verify_equal(any(pushed.hidden.values()), expected=False)
    verify_equal(pushed.tests_changed, expected=True)


def test_check_pushed_reports_an_untouched_head_as_unchanged(tmp_path: Path) -> None:
    _, fixture = _real_fixture()
    box = fx.materialize(fixture, "review", tmp_path / "sb")
    pushed = wv_pushed.check_pushed(box, fixture, "review", sys.executable)
    verify_equal(pushed.head, box.head_sha)
    verify_equal(pushed.tests_changed, expected=False)


def test_unpack_archive_names_a_corrupt_archive_as_unreadable(tmp_path: Path) -> None:
    archive = tmp_path / "junk.tar"
    archive.write_text("not a tar archive", encoding="utf-8")
    with pytest.raises(HarnessError, match="not a readable tar archive") as caught:
        fx.unpack_archive(archive, tmp_path / "out")
    verify("outside the export" not in str(caught.value))


# Tests of source diff (D6)


def test_source_changed_is_false_for_a_clean_tree_and_true_when_git_fails(tmp_path: Path) -> None:
    _, fixture = _real_fixture()
    box = fx.materialize(fixture, "review", tmp_path / "sb")
    verify_equal(wv_sourcediff.source_changed(box, "REVIEW.md"), expected=False)
    broken = box._replace(head_sha="f" * 40)
    verify_equal(wv_sourcediff.source_changed(broken, "REVIEW.md"), expected=True)


# Tests of one command line (D7)


def test_the_fixture_module_has_no_main_block_and_the_pack_module_has_one() -> None:
    verify('if __name__ == "__main__"' not in Path(fx.__file__).read_text(encoding="utf-8"))
    verify('if __name__ == "__main__"' in Path(wv_fixture_pack.__file__).read_text("utf-8"))
