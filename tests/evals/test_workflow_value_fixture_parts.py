"""Tests for the part files of evals/workflow_value/wv_fixture_parts.py.

A fixture folder holds `fixture.json` and parts `files-<n>.json`. The tests build small
folders under `tmp_path`. No git, no network.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_fixture as fx
from evals.workflow_value import wv_fixture_pack as fxp
from evals.workflow_value import wv_fixture_parts as parts
from evals.workflow_value.wv_types import HarnessError
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc

MIN_PARTS = 2
SAMPLE: Doc = fx.load("duration")


def _lines(part: Doc) -> int:
    return len(parts.render(part).splitlines())


def _write(folder: Path, name: str, part: Doc) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps(part, indent=1) + "\n", encoding="utf-8")


def _body(size: int) -> list[str]:
    return [f"line {i}" for i in range(size)]


def test_split_keeps_every_part_under_the_target_and_loses_nothing() -> None:
    trees = {k: SAMPLE[k] for k in parts.TREE_FIELDS}
    split = parts.split_trees(trees)
    verify(len(split) >= MIN_PARTS)
    verify_equal([_lines(p) <= parts.PART_TARGET_LINES for p in split], [True] * len(split))
    for field in parts.TREE_FIELDS:
        merged = {path: body for p in split for path, body in p[field].items()}
        verify_equal(list(merged), list(trees[field]))
        verify_equal(merged, trees[field])


def test_split_gives_every_part_both_sections() -> None:
    for part in parts.split_trees({k: SAMPLE[k] for k in parts.TREE_FIELDS}):
        verify_equal(list(part), list(parts.TREE_FIELDS))


def test_split_of_small_trees_is_one_part() -> None:
    trees = {"base_files": {"a.py": ["x"]}, "pr_files": {"b.py": ["y"]}}
    verify_equal(parts.split_trees(trees), [trees])


def test_split_of_empty_trees_is_one_part_with_empty_sections() -> None:
    verify_equal(parts.split_trees({}), [{"base_files": {}, "pr_files": {}}])


def test_one_path_between_target_and_max_fills_a_part_alone() -> None:
    big = {"base_files": {"big.py": _body(290)}, "pr_files": {"small.py": ["x"]}}
    split = parts.split_trees(big)
    verify_equal([list(p["base_files"]) for p in split], [["big.py"], []])
    verify_equal(list(split[1]["pr_files"]), ["small.py"])
    verify(parts.PART_TARGET_LINES < _lines(split[0]) <= parts.PART_MAX_LINES)


def test_one_path_over_the_max_is_refused() -> None:
    with pytest.raises(HarnessError, match=r"base_files: huge\.py needs \d+ lines"):
        parts.split_trees({"base_files": {"huge.py": _body(300)}})


def test_load_merges_parts_in_number_order_not_name_order(tmp_path: Path) -> None:
    folder = tmp_path / "f"
    for number in (10, 2, 1, 9):
        _write(folder, parts.part_name(number), {"base_files": {f"p{number}.py": ["x"]}})
    verify_equal(
        list(parts.load_parts(folder)["base_files"]), ["p1.py", "p2.py", "p9.py", "p10.py"]
    )


def test_a_path_in_two_parts_of_one_section_is_an_error(tmp_path: Path) -> None:
    folder = tmp_path / "f"
    _write(folder, "files-1.json", {"pr_files": {"a.py": ["x"]}})
    _write(folder, "files-2.json", {"pr_files": {"a.py": ["y"], "b.py": ["z"]}})
    with pytest.raises(
        HarnessError, match=r"files-2\.json: pr_files paths \['a\.py'\] are in two parts"
    ):
        parts.load_parts(folder)


def test_a_path_in_the_base_and_the_pr_section_is_not_a_duplicate(tmp_path: Path) -> None:
    folder = tmp_path / "f"
    _write(folder, "files-1.json", {"base_files": {"a.py": ["x"]}})
    _write(folder, "files-2.json", {"pr_files": {"a.py": ["y"]}})
    verify_equal(
        parts.load_parts(folder), {"base_files": {"a.py": ["x"]}, "pr_files": {"a.py": ["y"]}}
    )


def test_a_folder_with_no_part_is_an_error(tmp_path: Path) -> None:
    folder = tmp_path / "f"
    _write(folder, "fixture.json", {"name": "f"})
    _write(folder, "files.json", {"base_files": {}})
    with pytest.raises(HarnessError, match="no part file"):
        parts.load_parts(folder)


def test_a_part_name_without_a_number_is_an_error(tmp_path: Path) -> None:
    folder = tmp_path / "f"
    _write(folder, "files-1.json", {"base_files": {}})
    _write(folder, "files-x.json", {"base_files": {}})
    with pytest.raises(HarnessError, match=r"files-x\.json: a part file must be named"):
        parts.load_parts(folder)


def test_a_part_with_a_field_that_is_not_a_section_is_an_error(tmp_path: Path) -> None:
    folder = tmp_path / "f"
    _write(folder, "files-1.json", {"name": "other"})
    with pytest.raises(HarnessError, match="'name' is not a file section"):
        parts.load_parts(folder)


def test_a_section_that_is_not_an_object_is_an_error(tmp_path: Path) -> None:
    folder = tmp_path / "f"
    _write(folder, "files-1.json", {"base_files": ["a.py"]})
    with pytest.raises(HarnessError, match="base_files is not an object"):
        parts.load_parts(folder)


def test_write_parts_removes_a_part_that_an_earlier_write_left(tmp_path: Path) -> None:
    folder = tmp_path / "f"
    _write(folder, "files-1.json", {"base_files": {"old.py": ["x"]}})
    _write(folder, "files-7.json", {"base_files": {"old.py": ["x"]}})
    parts.write_parts({"base_files": {"new.py": ["y"]}}, folder)
    verify_equal(sorted(p.name for p in folder.glob("files-*.json")), ["files-1.json"])
    verify_equal(parts.load_parts(folder), {"base_files": {"new.py": ["y"]}, "pr_files": {}})


def test_save_of_a_tree_that_no_part_holds_changes_no_file(tmp_path: Path) -> None:
    folder = tmp_path / "f"
    fx.save({"name": "old", "base_files": {"a.py": ["x"]}, "pr_files": {}}, folder)
    before = {path.name: path.read_bytes() for path in folder.iterdir()}
    huge = {"name": "new", "base_files": {"huge.py": _body(300)}, "pr_files": {}}
    with pytest.raises(HarnessError, match=r"huge\.py needs \d+ lines"):
        fx.save(huge, folder)
    verify_equal({path.name: path.read_bytes() for path in folder.iterdir()}, before)


def test_part_problems_names_a_part_over_the_max(tmp_path: Path) -> None:
    folder = tmp_path / "f"
    _write(folder, "files-1.json", {"base_files": {"a.py": ["x"]}})
    _write(folder, "files-2.json", {"base_files": {"big.py": _body(300)}})
    verify_equal(parts.part_problems(folder), ["files-2.json: 306 lines, a part holds 300"])


def test_part_problems_is_empty_for_parts_at_the_max(tmp_path: Path) -> None:
    folder = tmp_path / "f"
    _write(folder, "files-1.json", {"base_files": {"big.py": _body(294)}})
    verify_equal(len((folder / "files-1.json").read_text(encoding="utf-8").splitlines()), 300)
    verify_equal(parts.part_problems(folder), [])


def test_part_problems_reports_a_folder_with_no_part(tmp_path: Path) -> None:
    (tmp_path / "f").mkdir()
    verify_equal(len(parts.part_problems(tmp_path / "f")), 1)
    verify("no part file" in parts.part_problems(tmp_path / "f")[0])


def test_validate_command_names_a_part_over_the_max(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fx.save(SAMPLE, tmp_path / "mini")
    monkeypatch.setattr(fx, "FIXTURES", tmp_path)
    monkeypatch.setattr(fxp, "validate", lambda _fixture, _python: [])
    verify_equal(fxp.main(["validate", "mini"]), 0)
    _write(tmp_path / "mini", "files-3.json", {"base_files": {"big.py": _body(300)}})
    verify_equal(fxp.main(["validate", "mini"]), 1)
    out = capsys.readouterr().out
    verify("mini: FAILED" in out)
    verify("files-3.json: 306 lines, a part holds 300" in out)


def test_validate_command_reports_a_duplicate_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fx.save(SAMPLE, tmp_path / "mini")
    first = next(iter(SAMPLE["base_files"]))
    _write(tmp_path / "mini", "files-3.json", {"base_files": {first: ["x"]}})
    monkeypatch.setattr(fx, "FIXTURES", tmp_path)
    verify_equal(fxp.main(["validate", "mini"]), 1)
    verify("are in two parts" in capsys.readouterr().out)


def test_shipped_fixtures_have_parts_that_pass_the_rules() -> None:
    for name in fx.names():
        folder = fx.fixture_folder(name)
        verify_equal(parts.part_problems(folder), [])
        verify((folder / "files-1.json").is_file(), name)
        verify(not (folder / "files.json").exists(), name)
