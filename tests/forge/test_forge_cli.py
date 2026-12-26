"""The Forge command line (issue #8535)."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scripts.forge import __main__ as forge
from scripts.forge.build import build_profile, current_picks
from scripts.forge.hub import hub_call, parse_results
from scripts.forge.labels import session_ref
from scripts.forge.schema import Window
from scripts.forge.store import Forge
from tests.forge.forge_helpers import (
    NEXT,
    OTHER_PICK,
    REVIEW,
    SETTINGS,
    WEEK,
    Work,
    assistant,
    hub_results,
    hub_rows,
    profile,
    result,
    write_transcript,
)
from tests.lib.expectations import expect, expect_equal

REVIEW_ARGS = ["--kind", "skill", "--name", "review", "--at"]
WINDOW_ARGS = ["--start", WEEK.start, "--end", WEEK.end]


@pytest.fixture
def store(tmp_path: Path) -> str:
    path = tmp_path / "store"
    Forge(path).add([profile()])
    Forge(path).add([profile(window=NEXT, work=Work(output=200))])
    return str(path)


def hub_answer(tmp_path: Path) -> str:
    """Save an empty hub answer for the live router picks.

    Returns:
        Its path.
    """
    params = hub_call(current_picks(forge.ROUTER), WEEK)["params"]
    path = tmp_path / "hub.json"
    text = json.dumps({"params": params, "result": {"columns": [], "rows": []}})
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_get_prints_the_baseline(store: str, capsys: pytest.CaptureFixture[str]) -> None:
    expect_equal(forge.main(["--store", store, "get", *REVIEW_ARGS, WEEK.end]), 0)
    done = capsys.readouterr()
    expect_equal((json.loads(done.out)["version"], done.err), (WEEK.version, ""))
    expect_equal(forge.main(["--store", store, "get", *REVIEW_ARGS, "2026-01-01"]), 2)
    expect("no baseline" in capsys.readouterr().err, "the reason is missing")


def test_get_says_when_a_later_build_can_change_the_answer(
    store: str, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(forge.main(["--store", store, "get", *REVIEW_ARGS, "2026-12-16"]), 0)
    expect("can change the answer" in capsys.readouterr().err, "no note on an open date")


def test_get_exits_1_for_a_thin_baseline(tmp_path: Path) -> None:
    Forge(tmp_path).add([profile(sessions=1)])
    args = ["--store", str(tmp_path), "get", *REVIEW_ARGS, WEEK.end]
    expect_equal(forge.main(args), 1)
    expect_equal(forge.main([*args, "--allow-ungradeable"]), 0)


def test_check_exits_with_the_verdict(store: str, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["--store", store, "check", *REVIEW_ARGS, WEEK.end, "--candidate"]
    expect_equal(forge.main([*args, NEXT.version]), 1)
    checks = json.loads(capsys.readouterr().out)["checks"]
    drift = [check["name"] for check in checks if check["status"] == "fail"]
    expect_equal(drift, ["output_tokens_p50"])
    expect_equal(forge.main([*args, "absent"]), 2)


def test_check_passes_equal_behavior(tmp_path: Path) -> None:
    Forge(tmp_path).add([profile()])
    Forge(tmp_path).add([profile(window=NEXT)])
    args = ["--store", str(tmp_path), "check", *REVIEW_ARGS, WEEK.end]
    expect_equal(forge.main([*args, "--candidate", NEXT.version]), 0)


def test_check_refuses_a_candidate_that_is_not_later(
    store: str, capsys: pytest.CaptureFixture[str]
) -> None:
    # The second window ends later and holds a day of the first one.
    shared = Window.parse("2026-12-07", "2026-12-20")
    Forge(Path(store)).add([profile(window=shared)])
    args = ["--store", store, "check", *REVIEW_ARGS, WEEK.end, "--candidate"]
    for version in (WEEK.version, shared.version):
        expect_equal(forge.main([*args, version]), 2)
        expect("starts before the baseline" in capsys.readouterr().err, "the reason is missing")


def test_list_prints_each_version(store: str, capsys: pytest.CaptureFixture[str]) -> None:
    expect_equal(forge.main(["--store", store, "list"]), 0)
    expect_equal(len(capsys.readouterr().out.splitlines()), 2)


def test_list_refuses_a_path_that_is_no_store(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(forge.main(["--store", str(tmp_path / "absent"), "list"]), 2)
    expect("no profile store" in capsys.readouterr().err, "the reason is missing")


def test_a_window_that_is_still_open_is_refused() -> None:
    expect_equal(forge.main(["hub-call", "--start", "2026-12-01", "--end", "2999-01-01"]), 2)


def test_a_window_that_ends_today_is_closed(capsys: pytest.CaptureFixture[str]) -> None:
    today = datetime.now(UTC).date().isoformat()
    expect_equal(forge.main(["hub-call", "--start", "2026-12-01", "--end", today]), 0)
    expect(today in capsys.readouterr().out, "the window end is missing")


def test_build_keeps_the_busiest_skills_up_to_the_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, skill in (("a", "ship"), ("b", "review"), ("c", "review")):
        write_transcript(tmp_path, name, [assistant(name, attributionSkill=skill)])
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    args = ["--store", str(tmp_path / "store"), "build", *WINDOW_ARGS, "--limit", "1"]
    expect_equal(forge.main([*args, "--hub-results", hub_answer(tmp_path)]), 0)
    kept = sorted(path.name for path in (tmp_path / "store" / "skill").iterdir())
    expect_equal(kept, ["review"])


def test_build_refuses_a_limit_below_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name, skill in (("a", "ship"), ("b", "review")):
        write_transcript(tmp_path, name, [assistant(name, attributionSkill=skill)])
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    args = ["--store", str(tmp_path / "store"), "build", *WINDOW_ARGS, "--limit", "-1"]
    expect_equal(forge.main([*args, "--hub-results", hub_answer(tmp_path)]), 2)
    expect("--limit" in capsys.readouterr().err, "the message does not name the option")


def test_build_stores_a_version_and_names_what_it_left_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    write_transcript(tmp_path, "a", [assistant("a"), result("a")])
    write_transcript(tmp_path, "b", [assistant("b", cwd="/w/trial-3/repo")])
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    args = ["--store", str(tmp_path / "store"), "build", *WINDOW_ARGS]
    args += ["--hub-results", hub_answer(tmp_path)]

    expect_equal(forge.main(args), 0)
    first = capsys.readouterr()
    expect("skill review" in first.out, "the review skill has no profile")
    expect("read 2 transcript files: left out 1" in first.err, first.err)
    # The hub answer is empty, so each pick of another provider has no profile.
    expect("no session in its store (hub)" in first.err, first.err)

    expect_equal(forge.main(args), 0)
    expect("0 written" in capsys.readouterr().out, "the second build wrote a version")


def test_sources_finds_the_files_of_a_subagent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # The records of an agent carry the session id of the parent. The file does not.
    run = assistant("parent", attributionSkill=None, attributionAgent="analyst")
    write_transcript(tmp_path, "parent", [assistant("parent")])
    paths = [write_transcript(tmp_path, f"parent/subagents/agent-{i}", [run]) for i in ("x", "y")]
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    args = ["--store", str(tmp_path / "store")]
    build = ["build", *WINDOW_ARGS, "--hub-results", hub_answer(tmp_path)]
    expect_equal(forge.main([*args, *build]), 0)
    capsys.readouterr()

    analyst = ["--kind", "agent", "--name", "analyst", "--at", WEEK.end]
    expect_equal(forge.main([*args, "sources", *analyst]), 0)

    ref = session_ref("parent")
    lines = [f"{ref} {path}" for path in paths] + ["1 of 1 sessions found on this host"]
    expect_equal(capsys.readouterr().out.splitlines(), lines)


def test_sources_says_when_the_hub_was_graded(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    hub = parse_results(hub_results(hub_rows()), [OTHER_PICK], WEEK)
    built = build_profile(OTHER_PICK, WEEK, [], hub)
    if built is None:
        pytest.fail("no profile")
    Forge(tmp_path).add([built])
    args = ["--kind", "model", "--name", "gpt-6.2-sol", "--effort", "high", "--at", WEEK.end]
    expect_equal(forge.main(["--store", str(tmp_path), "sources", *args]), 2)
    expect("hub-call" in capsys.readouterr().err, "the next step is missing")


def test_hub_call_prints_the_call_for_the_router_picks(
    capsys: pytest.CaptureFixture[str],
) -> None:
    expect_equal(forge.main(["hub-call", *WINDOW_ARGS]), 0)
    expect_equal(json.loads(capsys.readouterr().out), hub_call(current_picks(forge.ROUTER), WEEK))


def test_build_refuses_missing_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    args = ["--store", str(tmp_path / "s"), "build", *WINDOW_ARGS, "--hub-results"]
    expect_equal(forge.main([*args, str(tmp_path / "absent.json")]), 2)
    answer = hub_answer(tmp_path)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    expect_equal(forge.main([*args, answer]), 2)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    write_transcript(tmp_path, "a", [])
    expect_equal(forge.main([*args, answer]), 2)


def settings_without(key: str) -> str:
    left = {name: value for name, value in SETTINGS.items() if name != key}
    return json.dumps({"sources": {"transcripts": left}})


@pytest.mark.parametrize("text", ["{}", "[]", "{", None, *map(settings_without, SETTINGS)])
def test_a_bad_settings_file_is_an_input_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    text: str | None,
) -> None:
    config = tmp_path / "config.json"
    if text is not None:
        config.write_text(text, encoding="utf-8")
    monkeypatch.setattr(forge, "JUDGE_CONFIG", config)
    Forge(tmp_path).add([profile()])
    expect_equal(forge.main(["--store", str(tmp_path), "sources", *REVIEW_ARGS, WEEK.end]), 2)
    expect("transcript settings unreadable" in capsys.readouterr().err, "the reason is missing")


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need Developer Mode on Windows")
def test_a_transcript_that_vanishes_is_an_input_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    write_transcript(tmp_path, "a", []).with_name("gone.jsonl").symlink_to(tmp_path / "absent")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    Forge(tmp_path).add([profile()])
    expect_equal(forge.main(["--store", str(tmp_path), "sources", *REVIEW_ARGS, WEEK.end]), 2)
    expect("file error" in capsys.readouterr().err, "the reason is missing")
    expect_equal(Forge(tmp_path).versions(REVIEW), [WEEK.version])
