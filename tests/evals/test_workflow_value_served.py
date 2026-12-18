"""Tests for `wv_served`: the `served.json` export and the session list of a run folder."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_pipeline_models, wv_served
from evals.workflow_value.wv_types import HarnessError
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

ROW = {
    "session_id": "s1",
    "models": ["claude-sonnet-5-5"],
    "tokens": 1200,
    "errors": 0,
    "efforts": ["high"],
}


def _line(**changes: object) -> str:
    return json.dumps({**ROW, **changes})


def test_the_export_has_the_shape_that_confirm_models_reads() -> None:
    served = wv_served.build_served([_line(), _line(session_id="s2", tokens=5, models=["a", "b"])])
    verify_equal(served["s1"], {k: v for k, v in ROW.items() if k != "session_id"})
    verify_equal(sorted(served), ["s1", "s2"])
    entry = wv_pipeline_models.served_of(served["s2"])
    verify_equal(
        (entry.models, entry.tokens, entry.errors, entry.efforts), (["a", "b"], 5, 0, ["high"])
    )


def test_blank_lines_are_skipped() -> None:
    verify_equal(sorted(wv_served.build_served(["", _line(), "  "])), ["s1"])


def test_a_repeated_session_id_is_refused() -> None:
    with pytest.raises(HarnessError, match="line 2: session_id s1 appears two times"):
        wv_served.build_served([_line(), _line(tokens=7)])


@pytest.mark.parametrize("tokens", ["1200", 12.5, None, True, -1])
def test_a_token_count_that_is_not_an_integer_is_refused(tokens: object) -> None:
    with pytest.raises(HarnessError, match="tokens must be an integer"):
        wv_served.build_served([_line(tokens=tokens)])


def test_an_error_count_that_is_not_an_integer_is_refused() -> None:
    with pytest.raises(HarnessError, match="errors must be an integer"):
        wv_served.build_served([_line(errors="0")])


@pytest.mark.parametrize("key", ["models", "efforts"])
@pytest.mark.parametrize("value", ["claude", [1], None])
def test_a_list_field_that_is_not_a_list_of_text_is_refused(key: str, value: object) -> None:
    with pytest.raises(HarnessError, match=f"{key} must be a list of text"):
        wv_served.build_served([_line(**{key: value})])


@pytest.mark.parametrize("session", ["", None, 5])
def test_a_missing_or_empty_session_id_is_refused(session: object) -> None:
    with pytest.raises(HarnessError, match="session_id is missing or empty"):
        wv_served.build_served([_line(session_id=session)])


def test_a_row_that_is_not_an_object_or_not_json_is_refused() -> None:
    with pytest.raises(HarnessError, match="not a JSON object"):
        wv_served.build_served(["[1]"])
    with pytest.raises(HarnessError, match="line 1: not valid JSON"):
        wv_served.build_served(["{"])


def test_the_export_command_writes_the_file(tmp_path: Path) -> None:
    rows, out = tmp_path / "rows.jsonl", tmp_path / "served.json"
    rows.write_text(_line() + "\n", encoding="utf-8")
    verify_equal(wv_served.main(["export", "--rows", str(rows), "--out", str(out)]), 0)
    verify_equal(json.loads(out.read_text(encoding="utf-8"))["s1"]["tokens"], 1200)


def test_a_refused_export_writes_no_file_and_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows, out = tmp_path / "rows.jsonl", tmp_path / "served.json"
    rows.write_text(_line() + "\n" + _line() + "\n", encoding="utf-8")
    verify_equal(wv_served.main(["export", "--rows", str(rows), "--out", str(out)]), 2)
    verify("appears two times" in capsys.readouterr().err)
    verify(not out.exists())


def test_a_missing_rows_file_exits_2(tmp_path: Path) -> None:
    code = wv_served.main(["export", "--rows", str(tmp_path / "no"), "--out", str(tmp_path / "o")])
    verify_equal(code, 2)


def _attempt(runs: Path, name: str, facts: object) -> None:
    folder = runs / name
    folder.mkdir()
    (folder / "record.json").write_text(
        json.dumps({"run_id": name, "facts": facts}), encoding="utf-8"
    )


def test_the_sessions_command_prints_each_session_id_one_time(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _attempt(tmp_path, "a-a1", {"session": "s1"})
    _attempt(tmp_path, "b-a1", {"session": "s2"})
    _attempt(tmp_path, "c-a1", {"session": "s1"})
    _attempt(tmp_path, "d-a1", {"session": None})
    _attempt(tmp_path, "e-a1", None)
    verify_equal(wv_served.session_ids(tmp_path), ["s1", "s2"])
    verify_equal(wv_served.main(["sessions", "--runs", str(tmp_path)]), 0)
    verify_equal(capsys.readouterr().out, "s1\ns2\n")


def test_the_sessions_command_prints_nothing_for_an_empty_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    verify_equal(wv_served.main(["sessions", "--runs", str(tmp_path)]), 0)
    verify_equal(capsys.readouterr().out, "")
