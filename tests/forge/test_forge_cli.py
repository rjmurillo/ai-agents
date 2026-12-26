"""The Forge command line (issue #8535)."""

from __future__ import annotations

import copy
import json
from typing import TYPE_CHECKING

import pytest

from scripts.forge import __main__ as forge
from scripts.forge.build import build_profile, current_picks
from scripts.forge.hub import hub_call, parse_results
from scripts.forge.measure import grade
from scripts.forge.schema import ForgeError
from scripts.forge.store import Forge, digest_of
from tests.forge.forge_helpers import (
    NEXT,
    OTHER_PICK,
    REVIEW,
    WEEK,
    assistant,
    hub_results,
    hub_rows,
    profile,
    result,
    tally,
    write_transcript,
)

if TYPE_CHECKING:
    from pathlib import Path


def cli_store(tmp_path: Path) -> Path:
    store = tmp_path / "store"
    Forge(store).add([profile()])
    Forge(store).add([profile(window=NEXT, output=200)])
    return store


REVIEW_ARGS = ["--kind", "skill", "--name", "review", "--at"]


def test_cli_get_prints_the_baseline(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    store = str(cli_store(tmp_path))
    assert forge.main(["--store", store, "get", *REVIEW_ARGS, "2026-12-08"]) == 0
    assert json.loads(capsys.readouterr().out)["version"] == WEEK.version
    assert forge.main(["--store", store, "get", *REVIEW_ARGS, "2026-01-01"]) == 2
    assert "no baseline" in capsys.readouterr().err


def test_cli_get_exits_1_for_a_thin_baseline(tmp_path: Path) -> None:
    thin = build_profile(REVIEW, WEEK, [tally(1)], {})
    assert thin is not None
    Forge(tmp_path).add([thin])
    args = ["--store", str(tmp_path), "get", *REVIEW_ARGS, "2026-12-08"]
    assert forge.main(args) == 1
    assert forge.main([*args, "--allow-ungradeable"]) == 0


def test_cli_check_exit_code_is_the_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["--store", str(cli_store(tmp_path)), "check", *REVIEW_ARGS, "2026-12-08"]
    assert forge.main([*args, "--candidate", WEEK.version]) == 0
    capsys.readouterr()
    assert forge.main([*args, "--candidate", NEXT.version]) == 1
    checks = json.loads(capsys.readouterr().out)["checks"]
    assert [c["name"] for c in checks if c["status"] == "fail"] == ["output_tokens_p50"]
    assert forge.main([*args, "--candidate", "absent"]) == 2


def test_cli_list_prints_each_version(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert forge.main(["--store", str(cli_store(tmp_path)), "list"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 2


def test_cli_refuses_a_window_that_is_still_open() -> None:
    assert forge.main(["hub-call", "--start", "2026-12-01", "--end", "2999-01-01"]) == 2


def test_cli_builds_from_transcripts_and_finds_its_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root, store, answer = tmp_path / "claude", str(tmp_path / "store"), tmp_path / "hub.json"
    write_transcript(root, "a", [assistant("a"), result("a")])
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(root))
    window = ["--start", WEEK.start, "--end", WEEK.end]
    assert forge.main(["hub-call", *window]) == 0
    params = json.loads(capsys.readouterr().out)["params"]
    answer.write_text(json.dumps({"params": params, "result": {"columns": [], "rows": []}}))

    build = ["--store", store, "build", *window, "--hub-results", str(answer)]
    assert forge.main(build) == 0
    assert "skill review" in capsys.readouterr().out
    assert forge.main(build) == 0
    assert "0 written" in capsys.readouterr().out

    assert forge.main(["--store", store, "sources", *REVIEW_ARGS, WEEK.end]) == 0
    assert "1 of 1 sessions" in capsys.readouterr().out


def test_cli_sources_says_when_the_hub_was_graded(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    built = build_profile(
        OTHER_PICK, WEEK, [], parse_results(hub_results(hub_rows()), [OTHER_PICK], WEEK)
    )
    assert built is not None
    Forge(tmp_path).add([built])
    args = ["--kind", "model", "--name", "gpt-6.2-sol", "--effort", "high", "--at", WEEK.end]
    assert forge.main(["--store", str(tmp_path), "sources", *args]) == 2
    assert "hub-call" in capsys.readouterr().err


def test_cli_build_refuses_missing_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    window = ["--start", WEEK.start, "--end", WEEK.end]
    args = ["--store", str(tmp_path / "s"), "build", *window, "--hub-results"]
    assert forge.main([*args, str(tmp_path / "absent.json")]) == 2
    answer = tmp_path / "hub.json"
    call = hub_call(current_picks(forge.ROUTER), WEEK)
    answer.write_text(json.dumps({"params": call["params"], "result": {"rows": []}}))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    assert forge.main([*args, str(answer)]) == 2
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "c"))
    write_transcript(tmp_path / "c", "a", [])
    assert forge.main([*args, str(answer)]) == 2


def test_grade_refuses_profiles_from_different_stores() -> None:
    left, right = profile(), copy.deepcopy(profile())
    right["graded_source"] = "hub"
    with pytest.raises(ForgeError, match="candidate is from hub"):
        grade(left, right)


def test_the_digest_covers_every_field() -> None:
    one = profile()
    for name in one.keys() - {"digest"}:
        changed = copy.deepcopy(one)
        changed[name] = "changed"  # type: ignore[literal-required]
        assert digest_of(changed) != one["digest"], name
