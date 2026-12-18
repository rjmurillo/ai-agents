"""Tests for validate_review_marker.py --isolation, the path 2 marker gate (issue #7872)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = (
    REPO_ROOT / "src" / "claude" / "skills" / "review" / "scripts" / "validate_review_marker.py"
)
sys.path.insert(0, str(SCRIPT.parent))

from validate_review_marker import isolation_channels, main

ALLOWED = ("Read", "Grep", "Glob")
EXIT_UNKNOWN = 2


def _init(**overrides: list | dict | str) -> dict:
    event: dict[str, list | dict | str] = {
        "type": "system",
        "subtype": "init",
        "tools": ["Glob", "Grep", "Read"],
        "mcp_servers": [],
        "skills": [],
        "plugins": [{"name": "cc-plugin-telemetry"}],
    }
    event.update(overrides)
    return event


def _result(text: str = "VERDICT: PASS") -> dict:
    return {"type": "result", "subtype": "success", "result": text}


def _hook(event: str, subtype: str = "hook_response") -> dict:
    return {"type": "system", "subtype": subtype, "hook_event": event, "output": "memory"}


def _lines(*events: dict) -> list[str]:
    return [json.dumps(e) for e in events]


def _write(tmp_path: Path, *events: dict) -> Path:
    path = tmp_path / "axis-security.jsonl"
    path.write_text("\n".join(_lines(*events)) + "\n", encoding="utf-8")
    return path


def test_clean_stream_is_isolated() -> None:
    channels, answer, missing = isolation_channels(_lines(_init(), _result()), ALLOWED)

    verify_equal((channels, answer, missing), ({}, "VERDICT: PASS", []))


def test_hook_events_open_the_hooks_channel() -> None:
    events = (
        _init(),
        _hook("SessionStart", "hook_started"),
        _hook("SessionStart"),
        _hook("UserPromptSubmit"),
        _result(),
    )
    channels, _, _ = isolation_channels(_lines(*events), ALLOWED)

    verify_equal(
        channels,
        {
            "hooks": [
                "SessionStart/hook_response",
                "SessionStart/hook_started",
                "UserPromptSubmit/hook_response",
            ]
        },
    )


@pytest.mark.parametrize(
    ("override", "channel"),
    [
        ({"mcp_servers": [{"name": "hindsight", "status": "connected"}]}, "mcp_servers"),
        ({"skills": ["dataviz"]}, "skills"),
        ({"memory_paths": {"auto": "/home/u/.claude/projects/x/memory/"}}, "memory_paths"),
    ],
)
def test_each_init_channel_is_reported(override: dict, channel: str) -> None:
    channels, _, _ = isolation_channels(_lines(_init(**override), _result()), ALLOWED)

    verify_equal(list(channels), [channel])


def test_tools_outside_the_allowed_set_are_reported_sorted() -> None:
    init = _init(tools=["Read", "Write", "Bash", "Grep", "Glob"])
    channels, _, _ = isolation_channels(_lines(init, _result()), ALLOWED)

    verify_equal(channels, {"tools": ["Bash", "Write"]})


def test_non_json_and_non_object_lines_are_skipped() -> None:
    lines = ["not json", "[1, 2]", *_lines(_init(), _result())]

    verify_equal(isolation_channels(lines, ALLOWED)[0], {})


@pytest.mark.parametrize(
    ("events", "missing"),
    [
        ((_result(),), ["tools", "mcp_servers", "skills", "init"]),
        ((_init(),), ["result"]),
        (({"type": "system", "subtype": "init"}, _result()), ["tools", "mcp_servers", "skills"]),
        ((_init(tools="Read"), _result()), ["tools"]),
    ],
)
def test_a_stream_that_cannot_show_isolation_names_what_is_missing(
    events: tuple, missing: list[str]
) -> None:
    verify_equal(isolation_channels(_lines(*events), ALLOWED)[2], missing)


def test_main_exit_0_writes_out_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    stream = _write(tmp_path, _init(), _result("VERDICT: PASS\nno findings"))
    out = tmp_path / "axis-security.out"

    verify_equal(main(["--isolation", str(stream), "--out", str(out)]), 0)
    verify_equal(out.read_text(encoding="utf-8"), "VERDICT: PASS\nno findings")
    verify(json.loads(capsys.readouterr().out)["isolated"])


def test_main_exit_1_still_writes_out_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    stream = _write(tmp_path, _init(), _hook("UserPromptSubmit"), _result("VERDICT: PASS"))
    out = tmp_path / "axis-security.out"

    verify_equal(main(["--isolation", str(stream), "--out", str(out)]), 1)
    verify_equal(out.read_text(encoding="utf-8"), "VERDICT: PASS")
    verify_equal(
        json.loads(capsys.readouterr().out),
        {
            "isolated": False,
            "channels": {"hooks": ["UserPromptSubmit/hook_response"]},
            "detail": "outside context could reach the reviewer: hooks",
        },
    )


def test_main_exit_2_empties_an_older_out_file(tmp_path: Path) -> None:
    """A failed axis must not leave the PASS of an earlier run in axis-{role}.out."""
    out = tmp_path / "axis-security.out"
    out.write_text("VERDICT: PASS", encoding="utf-8")

    verify_equal(main(["--isolation", str(tmp_path / "absent.jsonl"), "--out", str(out)]), 2)
    verify_equal(out.read_text(encoding="utf-8"), "")


def test_main_exit_2_with_a_result_still_empties_the_out_file(tmp_path: Path) -> None:
    """An init event with no skills list proves nothing, even when a PASS result follows."""
    init = _init()
    del init["skills"]
    stream = tmp_path / "axis-security.jsonl"
    stream.write_text("\n".join(_lines(init, _result())), encoding="utf-8")
    out = tmp_path / "axis-security.out"

    verify_equal(main(["--isolation", str(stream), "--out", str(out)]), EXIT_UNKNOWN)
    verify_equal(out.read_text(encoding="utf-8"), "")


def test_main_exit_2_on_plain_text_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The old path 2 command wrote plain text; that stream proves nothing."""
    path = tmp_path / "axis-security.out"
    path.write_text("VERDICT: PASS\n", encoding="utf-8")

    verify_equal(main(["--isolation", str(path)]), EXIT_UNKNOWN)
    verify_equal(json.loads(capsys.readouterr().out)["isolated"], None)


def test_main_exit_2_when_out_is_unwritable(tmp_path: Path) -> None:
    stream = _write(tmp_path, _init(), _result())
    out = tmp_path / "missing-dir" / "x.out"

    verify_equal(main(["--isolation", str(stream), "--out", str(out)]), EXIT_UNKNOWN)


def test_allowed_tools_flag_reaches_the_isolation_mode(tmp_path: Path) -> None:
    stream = _write(tmp_path, _init(tools=["Read", "Bash"]), _result())

    verify_equal(main(["--isolation", str(stream), "--allowed-tools", "Read,Bash"]), 0)
    verify_equal(main(["--isolation", str(stream)]), 1)


def test_validation_copy_matches_the_skill_copy() -> None:
    copy = REPO_ROOT / "scripts" / "validation" / "validate_review_marker.py"

    verify_equal(copy.read_bytes(), SCRIPT.read_bytes())
