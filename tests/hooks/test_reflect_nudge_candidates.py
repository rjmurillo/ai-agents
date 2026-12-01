"""Workaround candidate count on the friction nudge.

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

fc = nudge.failure_classifier

STATE_DIR = "ai-agents-reflect-nudge"
SENTINEL = "SENTINEL-9b27e4-candidate-text"
# Different names and error lines: repeats of one failure fold into one candidate.
TOOLS = ("post_reply", "sync_labels", "render_page")
MIN_SENTINEL_HITS = 6
# Any value a test double accepts or returns.
AnyValue = Any
BASE_11 = (
    "reflect-trigger: this session shows friction (score 11, tier 1): "
    "4 permission denial(s), 1 Stop hook feedback message(s), and a longest "
    "error streak of 1. You can run /retrospective to review what went wrong."
)


def _bash(call_id: str, command: str, output: str, *, failed: bool) -> list[dict[str, Any]]:
    block: dict[str, Any] = {"type": "tool_result", "tool_use_id": call_id, "content": output}
    if failed:
        block["is_error"] = True
    use = {
        "type": "tool_use",
        "id": call_id,
        "name": "Bash",
        "input": {"command": command},
    }
    return [
        {"type": "assistant", "isSidechain": False, "message": {"content": [use]}},
        {"type": "user", "isSidechain": False, "message": {"content": [block]}},
    ]


def workaround(index: int = 0) -> list[dict[str, Any]]:
    """One failed call and the changed call that got past it.

    Returns:
        One failed call and the changed call that got past it.
    """
    tool = f"tools/{TOOLS[index]}.py"
    return [
        *_bash(
            f"w{index}a",
            f"{tool} --body-file {SENTINEL}-x.md",
            f"Exit code 2\nerror: {TOOLS[index]} rejected the body file {SENTINEL}",
            failed=True,
        ),
        *_bash(f"w{index}b", f"{tool} --body-file {SENTINEL}-y.md", "posted", failed=False),
    ]


def message(out: str) -> str:
    doc = json.loads(out)
    require_equal(set(doc), {"systemMessage"})
    return str(doc["systemMessage"])


def markers(state: Path) -> list[Path]:
    directory = state / STATE_DIR
    return sorted(directory.iterdir()) if directory.exists() else []


def base_message(records: list[Any]) -> str:
    return str(fc.build_friction_message(fc.compute_friction(records, 10), "reflect-trigger"))


class TestCountRidesOnAFiringNudge:
    @staticmethod
    def test_one_candidate_adds_an_integer_labeled_as_candidates(tmp_path: Path) -> None:
        records = [*friction_records(denials=4, feedback=1), *workaround()]
        code, out, _ = run_env(write_transcript(tmp_path / "t.jsonl", records), tmp_path / "s")
        text = message(out)
        require_equal(code, 0)
        require(text.startswith(base_message(records)), "text.startswith(base_message(records))")
        tail = text[len(base_message(records)) :]
        require(
            re.fullmatch(r" Workaround candidates, not confirmed: 1\.", tail),
            "re.fullmatch(' Workaround candidates, not confirmed: 1\\\\.', tail)",
        )

    @staticmethod
    def test_count_follows_the_number_of_candidates(tmp_path: Path) -> None:
        records = [*friction_records(denials=4, feedback=1), *workaround(0), *workaround(1)]
        _, out, _ = run_env(write_transcript(tmp_path / "t.jsonl", records), tmp_path / "s")
        require(
            message(out).endswith(" Workaround candidates, not confirmed: 2."),
            "message(out).endswith(' Workaround candidates, not confirmed: 2.')",
        )

    @staticmethod
    def test_no_candidates_keeps_the_message_byte_for_byte(tmp_path: Path) -> None:
        records = friction_records(denials=4, feedback=1)
        _, out, _ = run_env(write_transcript(tmp_path / "t.jsonl", records), tmp_path / "s")
        require_equal(message(out), BASE_11)
        require_equal(out, json.dumps({"systemMessage": BASE_11}) + "\n")


class TestCountChangesNothingElse:
    @staticmethod
    def test_candidates_below_the_threshold_fire_no_nudge(tmp_path: Path) -> None:
        records = [*workaround(0), *workaround(1), *workaround(2)]
        state = tmp_path / "s"
        code, out, err = run_env(write_transcript(tmp_path / "t.jsonl", records), state)
        require_equal((code, out), (0, ""))
        require(
            "silent" in err and "candidate" not in err, "'silent' in err and 'candidate' not in err"
        )
        require_equal(markers(state), [])

    @staticmethod
    def test_score_tier_and_marker_body_ignore_candidates(tmp_path: Path) -> None:
        records = [*friction_records(denials=4, feedback=1), *workaround()]
        state = tmp_path / "s"
        _, _, err = run_env(write_transcript(tmp_path / "t.jsonl", records), state)
        friction = fc.compute_friction(records, 10)
        require(
            f"friction score {friction.score} tier {friction.tier}" in err,
            "f'friction score {friction.score} tier {friction.tier}' in err",
        )
        (marker,) = markers(state)
        body = json.loads(marker.read_text(encoding="utf-8"))
        require_equal(set(body), {"v", "score", "tier", "denials", "stop_feedback", "streak"})

    @staticmethod
    def test_a_repeat_stop_in_the_same_tier_stays_silent(tmp_path: Path) -> None:
        state = tmp_path / "s"
        first = [*friction_records(denials=4, feedback=1), *workaround(0)]
        run_env(write_transcript(tmp_path / "t.jsonl", first), state)
        more = [*first, *workaround(1)]
        code, out, err = run_env(write_transcript(tmp_path / "t.jsonl", more), state)
        require_equal((code, out), (0, ""))
        require("already nudged" in err, "'already nudged' in err")

    @staticmethod
    @pytest.mark.parametrize("raw", ["0", "off"])
    def test_opt_out_still_silences_everything(raw: str, tmp_path: Path) -> None:
        records = [*friction_records(denials=4, feedback=1), *workaround()]
        transcript = write_transcript(tmp_path / "t.jsonl", records)
        require_equal(run_env(transcript, tmp_path / "s", {THRESHOLD_ENV: raw}), (0, "", ""))


class TestCountFailsOpen:
    @staticmethod
    def test_a_raising_candidate_finder_keeps_the_plain_message(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def boom(*_a: AnyValue, **_k: AnyValue) -> AnyValue:
            message = "finder broke"
            raise RuntimeError(message)

        monkeypatch.setattr(sys.modules[fc.__name__ + ".friction"], "workaround_candidates", boom)
        records = [*friction_records(denials=4, feedback=1), *workaround()]
        code, out, _ = run_env(write_transcript(tmp_path / "t.jsonl", records), tmp_path / "s")
        require_equal(code, 0)
        require_equal(message(out), base_message(records))

    @staticmethod
    def test_a_partial_event_budget_prints_no_count(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        records = [*friction_records(denials=4, feedback=1), *workaround()]
        monkeypatch.setattr(nudge, "MAX_FRICTION_RECORDS", len(records) - 2)
        code, out, err = run_env(write_transcript(tmp_path / "t.jsonl", records), tmp_path / "s")
        require_equal((code, out), (0, ""))
        require(
            "friction skipped: events budget" in err and "candidate" not in err,
            "'friction skipped: events budget' in err and 'candidate' not in err",
        )


class TestMessageContract:
    @staticmethod
    def test_no_transcript_text_reaches_any_output_or_marker(tmp_path: Path) -> None:
        records = [*friction_records(denials=4, feedback=1), *workaround(0), *workaround(1)]
        transcript = write_transcript(tmp_path / "t.jsonl", records)
        require(
            transcript.read_text(encoding="utf-8").count(SENTINEL) >= MIN_SENTINEL_HITS,
            "transcript.read_text(encoding='utf-8').count(SENTINEL) >= 6",
        )
        state = tmp_path / "s"
        _, out, err = run_env(transcript, state)
        require("candidates" in message(out), "'candidates' in message(out)")
        require(SENTINEL not in out + err, "SENTINEL not in out + err")
        require("post_reply" not in out + err, "'post_reply' not in out + err")
        require(
            all(SENTINEL not in m.read_text(encoding="utf-8") for m in markers(state)),
            "all((SENTINEL not in m.read_text(encoding='utf-8') for m in markers(state)))",
        )

    @staticmethod
    def test_template_is_fixed_and_names_only_the_retrospective_skill(tmp_path: Path) -> None:
        shapes = []
        for name, count in (("a", 1), ("b", 3)):
            records = [*friction_records(denials=4, feedback=1)]
            for index in range(count):
                records += workaround(index)
            _, out, _ = run_env(
                write_transcript(tmp_path / f"{name}.jsonl", records), tmp_path / name
            )
            shapes.append(re.sub(r"\d+", "N", message(out)))
        require_equal(shapes[0], shapes[1])
        require_equal(re.findall(r"/[a-z-]+", shapes[0]), ["/retrospective"])

    @staticmethod
    def test_message_addresses_the_user_and_gives_the_agent_no_instruction(tmp_path: Path) -> None:
        records = [*friction_records(denials=4, feedback=1), *workaround()]
        _, out, _ = run_env(write_transcript(tmp_path / "t.jsonl", records), tmp_path / "s")
        text = message(out)
        require(text.startswith("reflect-trigger: "), "text.startswith('reflect-trigger: ')")
        require(
            not re.search(
                r"\b(you must|do not|don't|claude|assistant|agent)\b", text, re.IGNORECASE
            ),
            'not re.search("\\\\b(you must|do not|don\'t|claude|assistant|agent)\\\\b", text, re.IGNORECASE)',
        )
        require(
            "decision" not in out and "block" not in out,
            "'decision' not in out and 'block' not in out",
        )
