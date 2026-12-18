"""Tests for validate_review_marker.py --isolation, the path 2 marker gate (issue #7872)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = (
    REPO_ROOT / "src" / "claude" / "skills" / "review" / "scripts" / "validate_review_marker.py"
)
sys.path.insert(0, str(SCRIPT.parent))

from validate_review_marker import inspect_isolation, main

ALLOWED = ("Read", "Grep", "Glob")


def _init(**overrides: object) -> dict[str, object]:
    event: dict[str, object] = {
        "type": "system",
        "subtype": "init",
        "tools": ["Glob", "Grep", "Read"],
        "mcp_servers": [],
        "skills": [],
        "plugins": [{"name": "cc-plugin-telemetry"}],
    }
    event.update(overrides)
    return event


def _assistant(tokens: int = 3000) -> dict[str, object]:
    usage = {
        "input_tokens": 10,
        "cache_creation_input_tokens": tokens,
        "cache_read_input_tokens": 0,
    }
    return {"type": "assistant", "message": {"usage": usage}}


def _result(text: str = "VERDICT: PASS") -> dict[str, object]:
    return {"type": "result", "subtype": "success", "result": text}


def _hook(event: str, subtype: str = "hook_response") -> dict[str, object]:
    return {"type": "system", "subtype": subtype, "hook_event": event, "output": "memory"}


def _lines(*events: object) -> list[str]:
    return [json.dumps(e) for e in events]


def _write(tmp_path: Path, *events: object) -> Path:
    path = tmp_path / "axis-security.jsonl"
    path.write_text("\n".join(_lines(*events)) + "\n", encoding="utf-8")
    return path


def test_clean_stream_is_isolated() -> None:
    report = inspect_isolation(_lines(_init(), _assistant(3600), _result()), ALLOWED)

    assert report.channels == {}
    assert report.result_text == "VERDICT: PASS"
    assert report.context_tokens == 3610


def test_hook_events_open_the_hooks_channel() -> None:
    events = (
        _init(),
        _hook("SessionStart", "hook_started"),
        _hook("SessionStart"),
        _hook("UserPromptSubmit"),
        _result(),
    )
    report = inspect_isolation(_lines(*events), ALLOWED)

    assert report.channels["hooks"] == {
        "SessionStart/hook_started": 1,
        "SessionStart/hook_response": 1,
        "UserPromptSubmit/hook_response": 1,
    }


@pytest.mark.parametrize(
    ("override", "channel"),
    [
        ({"mcp_servers": [{"name": "hindsight", "status": "connected"}]}, "mcp_servers"),
        ({"skills": ["dataviz"]}, "skills"),
        ({"memory_paths": {"auto": "/home/u/.claude/projects/x/memory/"}}, "memory_paths"),
    ],
)
def test_each_init_channel_is_reported(override: dict[str, object], channel: str) -> None:
    report = inspect_isolation(_lines(_init(**override), _result()), ALLOWED)

    assert list(report.channels) == [channel]


def test_tools_outside_the_allowed_set_are_reported_sorted() -> None:
    init = _init(tools=["Read", "Write", "Bash", "Grep", "Glob"])
    report = inspect_isolation(_lines(init, _result()), ALLOWED)

    assert report.channels == {"tools": ["Bash", "Write"]}


def test_allowed_tools_argument_changes_the_set() -> None:
    init = _init(tools=["Read", "Grep", "Glob", "Bash"])

    assert not inspect_isolation(_lines(init, _result()), [*ALLOWED, "Bash"]).channels


def test_non_json_and_non_object_lines_are_skipped() -> None:
    lines = ["not json", "[1, 2]", *_lines(_init(), _result())]

    assert not inspect_isolation(lines, ALLOWED).channels


def test_missing_init_raises() -> None:
    with pytest.raises(ValueError, match="no init event"):
        inspect_isolation(_lines(_result()), ALLOWED)


def test_missing_result_raises() -> None:
    with pytest.raises(ValueError, match="no result event"):
        inspect_isolation(_lines(_init()), ALLOWED)


def test_main_exit_0_writes_out_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    stream = _write(tmp_path, _init(), _result("VERDICT: PASS\nno findings"))
    out = tmp_path / "axis-security.out"

    assert main(["--isolation", str(stream), "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8") == "VERDICT: PASS\nno findings"
    assert json.loads(capsys.readouterr().out)["isolated"] is True


def test_main_exit_1_still_writes_out_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    stream = _write(tmp_path, _init(), _hook("UserPromptSubmit"), _result("VERDICT: PASS"))
    out = tmp_path / "axis-security.out"

    assert main(["--isolation", str(stream), "--out", str(out)]) == 1
    assert out.read_text(encoding="utf-8") == "VERDICT: PASS"
    printed = json.loads(capsys.readouterr().out)
    assert printed["isolated"] is False
    assert "hooks" in printed["detail"]


def test_main_exit_2_on_missing_file(tmp_path: Path) -> None:
    assert main(["--isolation", str(tmp_path / "absent.jsonl")]) == 2


def test_main_exit_2_on_plain_text_output(tmp_path: Path) -> None:
    """The old path 2 command wrote plain text; that stream proves nothing."""
    path = tmp_path / "axis-security.out"
    path.write_text("VERDICT: PASS\n", encoding="utf-8")

    assert main(["--isolation", str(path)]) == 2


def test_main_exit_2_when_out_is_unwritable(tmp_path: Path) -> None:
    stream = _write(tmp_path, _init(), _result())

    assert main(["--isolation", str(stream), "--out", str(tmp_path / "missing-dir" / "x.out")]) == 2


def test_cli_runs_as_a_script(tmp_path: Path) -> None:
    stream = _write(tmp_path, _init(skills=["loop"]), _result())
    run = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), "--isolation", str(stream)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )

    assert run.returncode == 1
    assert json.loads(run.stdout)["channels"] == {"skills": ["loop"]}


def test_allowed_tools_flag_reaches_the_isolation_mode(tmp_path: Path) -> None:
    stream = _write(tmp_path, _init(tools=["Read", "Bash"]), _result())

    assert main(["--isolation", str(stream), "--allowed-tools", "Read,Bash"]) == 0
    assert main(["--isolation", str(stream)]) == 1


def test_validation_copy_matches_the_skill_copy() -> None:
    copy = REPO_ROOT / "scripts" / "validation" / "validate_review_marker.py"

    assert copy.read_bytes() == SCRIPT.read_bytes()
