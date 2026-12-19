"""Exercise the offline judge with transcript records on disk."""

import json
import sys
from pathlib import Path

import pytest

from scripts.metrics.run_quality import main, report, score


def archive(path: Path, *commands: str) -> Path:
    path.parent.mkdir(exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        for index, command in enumerate(commands):
            use = {
                "type": "tool_use",
                "name": "Bash",
                "id": str(index),
                "input": {"command": command},
            }
            result = {
                "type": "tool_result",
                "tool_use_id": str(index),
                "is_error": command == "pytest fail",
                "content": "private output",
            }
            for role, block in (("assistant", use), ("user", result)):
                print(json.dumps({"type": role, "message": {"content": [block]}}), file=stream)
    return path


def test_organization_weights_runs_and_omits_content(tmp_path):
    test = "uv run python -m pytest private"
    archive(tmp_path / "a/private.jsonl", test, test, test)
    archive(tmp_path / "b/run.jsonl", "pytest fail", "pytest fail")
    archive(tmp_path / "b/clean.jsonl", test)
    result = report(tmp_path, 10, 1)
    assert "private" not in json.dumps(result)
    assert result["population"] == result["organization"]["runs"] == 3
    modes = result["organization"]["modes"]
    assert modes["redundant_tests"] == {"occurrences": 2, "affected_runs": 1, "run_fraction": 1 / 3}
    assert modes["failed_retry"]["occurrences"] == 1
    assert result["groups"]["b"]["modes"]["failed_retry"]["run_fraction"] == 0.5


@pytest.mark.parametrize(
    "commands",
    [
        ("pytest", "touch file", "pytest"),
        ("pytest a", "pytest b"),
        ("pytest fail", "pytest fail"),
        ("ruff check", "ruff check"),
        ("pytest && touch x", "pytest && touch x"),
    ],
)
def test_does_not_flag_other_checks_or_intervening_work(tmp_path, commands):
    assert score(archive(tmp_path / "run.jsonl", *commands))["redundant_tests"] == 0


def test_cli_reproducible_sample(tmp_path, monkeypatch, capsys):
    for index in range(10):
        archive(tmp_path / f"group/{index}.jsonl", "npm test")
    monkeypatch.setattr(sys, "argv", ["judge", str(tmp_path), "--size", "3", "--seed", "42"])
    assert main() == 0
    result = json.loads(capsys.readouterr().out)
    assert result == report(tmp_path, 3, 42)
    assert len({row["id"] for row in result["sample"]}) == 3
    assert result["sample"] != report(tmp_path, 3, 43)["sample"]


@pytest.mark.parametrize("data", ["", "private", "[]", '{"type":"user"}'])
def test_invalid_sample_fails_without_partial_output(tmp_path, monkeypatch, capsys, data):
    archive(tmp_path / "a/ok.jsonl", "pytest")
    (tmp_path / "a/bad.jsonl").write_text(data, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["judge", str(tmp_path)])
    assert main() == 2
    output = capsys.readouterr()
    assert not output.out and output.err and "private" not in output.err


def test_empty_archive_and_bad_size(tmp_path):
    with pytest.raises(ValueError, match="positive"):
        report(tmp_path, 0, 0)
    with pytest.raises(ValueError, match="expected"):
        report(tmp_path, 1, 0)
