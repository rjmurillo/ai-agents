"""Tests for the transport note, the noise floor line, and escaping of child text in reports."""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_helpers import (
    EVAL_DIR,
    Canned,
    StubRun,
    catalog,
    mwrep,
    mwt,
    read_markdown,
    registry_dict,
    rows_of,
    run_main,
    write_baseline,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path


NEW = catalog(**{"claude-opus-5-6": "2026-12-21"})
HOSTILE = "a | b @octocat `x`"
ESCAPED = "a \\| b @octocat 'x'"
DIFFERS = "transport differs from baseline: delta is not a model-only change"
NOISE = "Each live row is one run with no noise floor."


def test_default_transport_names_mirror_the_providers_module(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.syspath_prepend(str(EVAL_DIR))
    providers = importlib.import_module("_providers")
    expect_equal(set(mwt.DEFAULT_TRANSPORT_NAMES), set(providers.DEFAULT_ANTHROPIC_NAMES))


@pytest.mark.parametrize(
    ("baseline", "env", "note"),
    [
        ("claude-cli", "", DIFFERS),
        (None, "", "baseline transport not recorded"),
        ("claude-cli", "bedrock", DIFFERS),
    ],
)
def test_a_transport_mismatch_is_named_on_the_row(
    tmp_path: Path, baseline: str | None, env: str, note: str
) -> None:
    write_baseline(tmp_path, provider=baseline)
    run = StubRun(environ={"EVAL_PROVIDER": env})
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--live", run=run), 0)
    row = rows_of(tmp_path)[0]
    expect_equal(row["baseline_transport"], baseline or "not recorded")
    expect_equal(row["transport"], env or "anthropic")
    cells = [line for line in read_markdown(tmp_path).splitlines() if line.startswith("| `alpha`")]
    expect(cells[0].endswith(f"{note}` |"), f"detail ends with the note: {cells[0]}")


@pytest.mark.parametrize(
    ("baseline", "env"),
    [("anthropic-http", ""), ("claude-cli", "claude-cli"), ("Claude-API", "anthropic")],
)
def test_matching_transports_carry_no_warning(tmp_path: Path, baseline: str, env: str) -> None:
    write_baseline(tmp_path, provider=baseline)
    run = StubRun(environ={"EVAL_PROVIDER": env})
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--live", run=run), 0)
    markdown = read_markdown(tmp_path)
    expect("transport: baseline" in markdown, "both transports are shown")
    expect(DIFFERS not in markdown and "not recorded" not in markdown, "no warning")


def test_live_sections_end_with_the_noise_floor_line(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    expect_equal(run_main(tmp_path, registry_dict(), NEW, "--live", run=StubRun()), 0)
    section = read_markdown(tmp_path).split("## claude-opus-5-6")[1].strip()
    expect(section.endswith(NOISE), "the model section ends with the noise floor line")


def test_md_code_neutralizes_backticks_pipes_and_mentions() -> None:
    expect_equal(mwrep.md_code(HOSTILE), f"`{ESCAPED}`")
    expect_equal(mwrep.md_code(""), "")


def test_child_text_is_escaped_in_the_report_and_the_issue_body(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun(Canned(live_rc=2, live_err=HOSTILE))
    argv = ("--live", "--file-issues")
    expect_equal(run_main(tmp_path, registry_dict(), NEW, *argv, run=run), 1)
    body = (tmp_path / "out" / "issue-claude-opus-5-6.md").read_text(encoding="utf-8")
    for text in (read_markdown(tmp_path), body):
        expect(f"`live run exit 2: {ESCAPED}" in text, f"escaped inside a code span: {text[-300:]}")
        expect("`x`" not in text, "no raw backtick span survives")
