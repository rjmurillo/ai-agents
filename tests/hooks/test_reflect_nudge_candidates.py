"""The workaround candidate count on the friction nudge (issue #7950).

The count rides only on a friction nudge that already fires. It never fires a
nudge, and it never changes the score, the tier, the markers, or how often the
nudge shows. Each test runs the hook on a transcript and checks its output.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.hooks.friction_nudge_support import (
    THRESHOLD_ENV,
    friction_records,
    run_env,
    write_transcript,
)
from tests.hooks.reflect_nudge_support import nudge
from tests.require_support import require, require_equal

STATE_DIR = "ai-agents-reflect-nudge"
SENTINEL = "SENTINEL-9b27e4-candidate-text"
# Different names and error lines: repeats of one failure fold into one candidate.
TOOLS = ("post_reply", "sync_labels", "render_page")
BASE_11 = (
    "reflect-trigger: this session shows friction (score 11, tier 1): "
    "4 permission denial(s), 1 Stop hook feedback message(s), and a longest "
    "error streak of 1. You can run /retrospective to review what went wrong."
)


def _bash(call_id: str, command: str, output: str, failed: bool) -> list[dict[str, Any]]:
    block: dict[str, Any] = {"type": "tool_result", "tool_use_id": call_id, "content": output}
    if failed:
        block["is_error"] = True
    use = {"type": "tool_use", "id": call_id, "name": "Bash", "input": {"command": command}}
    return [
        {"type": "assistant", "isSidechain": False, "message": {"content": [use]}},
        {"type": "user", "isSidechain": False, "message": {"content": [block]}},
    ]


def _workaround(index: int = 0) -> list[dict[str, Any]]:
    """One failed call and the changed call that got past it."""
    tool = f"tools/{TOOLS[index]}.py"
    error = f"Exit code 2\nerror: {TOOLS[index]} cannot open {SENTINEL}: Permission denied"
    return _pair(tool, index, error)


def _pair(tool: str, index: int, error: str) -> list[dict[str, Any]]:
    return [
        *_bash(f"w{index}a", f"{tool} --body-file {SENTINEL}-x.md", error, True),
        *_bash(f"w{index}b", f"{tool} --body-file {SENTINEL}-y.md", "posted", False),
    ]


def _session(count: int) -> list[Any]:
    """A session at score 11, tier 1, with ``count`` workaround candidates."""
    records = friction_records(denials=4, feedback=1)
    for index in range(count):
        records += _workaround(index)
    return records


def _run(records: list[Any], root: Path, **kwargs: Any) -> tuple[int, str, str]:
    return run_env(write_transcript(root / "t.jsonl", records), root / "state", **kwargs)


def _message(out: str) -> str:
    return str(json.loads(out)["systemMessage"])


def _markers(root: Path) -> list[Path]:
    directory = root / "state" / STATE_DIR
    return sorted(directory.iterdir()) if directory.exists() else []


@pytest.mark.parametrize("count", [1, 2, 3])
def test_the_message_ends_with_the_count_labeled_as_not_confirmed(
    count: int, tmp_path: Path
) -> None:
    code, out, _ = _run(_session(count), tmp_path)
    require_equal(code, 0)
    require_equal(
        re.sub(r"\d+", "N", _message(out)),
        re.sub(r"\d+", "N", f"{BASE_11} Workaround candidates, not confirmed: 1."),
    )
    require(_message(out).endswith(f"not confirmed: {count}."), "the count is an exact integer")


def test_no_candidates_keeps_the_message_byte_for_byte(tmp_path: Path) -> None:
    _, out, _ = _run(_session(0), tmp_path)
    require_equal(out, json.dumps({"systemMessage": BASE_11}) + "\n")


def test_a_candidate_that_names_no_outside_blocker_is_not_counted(tmp_path: Path) -> None:
    records = [*_session(0), *_pair("tools/x.py", 0, "Exit code 2\nerror: unknown flag --body")]
    events = nudge.failure_classifier.events_from_records(records)
    require_equal(len(nudge.failure_classifier.workaround_candidates(events)), 1)
    _, out, _ = _run(records, tmp_path)
    require_equal(_message(out), BASE_11)


def test_candidates_below_the_threshold_fire_no_nudge(tmp_path: Path) -> None:
    records = [*_workaround(0), *_workaround(1), *_workaround(2)]
    code, out, err = _run(records, tmp_path)
    require_equal((code, out), (0, ""))
    require("silent" in err, "the status line says silent")
    require_equal(_markers(tmp_path), [])


def test_the_marker_holds_no_candidate_field(tmp_path: Path) -> None:
    _run(_session(1), tmp_path)
    (marker,) = _markers(tmp_path)
    body = json.loads(marker.read_text(encoding="utf-8"))
    require_equal(set(body), {"v", "score", "tier", "denials", "stop_feedback", "streak"})


def test_a_new_candidate_in_the_same_tier_stays_silent(tmp_path: Path) -> None:
    _run(_session(1), tmp_path)
    code, out, err = _run(_session(2), tmp_path)
    require_equal((code, out), (0, ""))
    require("already nudged" in err, "the status line says already nudged")


@pytest.mark.parametrize("raw", ["0", "off"])
def test_opt_out_still_silences_everything(raw: str, tmp_path: Path) -> None:
    require_equal(_run(_session(1), tmp_path, env={THRESHOLD_ENV: raw}), (0, "", ""))


def test_a_raising_finder_keeps_the_plain_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("finder broke")

    module = sys.modules[f"{nudge.failure_classifier.__name__}.friction"]
    monkeypatch.setattr(module, "workaround_candidates", boom)
    code, out, _ = _run(_session(1), tmp_path)
    require_equal(code, 0)
    require("not confirmed" not in out, "the count is dropped")
    require("/retrospective" in _message(out), "the nudge still fires")


def test_a_partial_event_budget_prints_no_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    records = _session(1)
    monkeypatch.setattr(nudge, "MAX_FRICTION_RECORDS", len(records) - 2)
    code, out, err = _run(records, tmp_path)
    require_equal((code, out), (0, ""))
    require("friction skipped: events budget" in err, "the status line names the budget")


def test_no_transcript_text_reaches_any_output_or_marker(tmp_path: Path) -> None:
    _, out, err = _run(_session(2), tmp_path)
    written = out + err + "".join(m.read_text(encoding="utf-8") for m in _markers(tmp_path))
    require("not confirmed: 2." in out, "the count is printed")
    require(SENTINEL not in written, "no command or error text is written")
    require(TOOLS[0] not in written, "no program name is written")
