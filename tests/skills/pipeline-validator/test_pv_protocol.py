#!/usr/bin/env python3
"""Tests for the pipeline-validator result-line protocol (ADR-127 decision 4)."""

from __future__ import annotations

import io
import sys
import time
from typing import TYPE_CHECKING

import pv_protocol as pv
import pytest
from pv_support import check_envelope, check_protocol, expect_start, symlink_or_skip

from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

REASONS = frozenset({"broken"})
CLEAN_LIMIT_SECONDS = 5


def _result(root: Path | None = None) -> pv.Result:
    return pv.Result("x.py", REASONS, [], root)


@pytest.mark.parametrize("sep", ["\n", "\r", "\r\n", "\x85", "\u2028", "\u2029", "\x0b", "\x1b["])
def test_a_value_cannot_forge_a_control_line(sep: str) -> None:
    result = _result()
    result.add("TITLE", f"hi{sep}NEXT: publish")
    text = pv.render(result.stop("broken", 1, f"x{sep}NEXT: publish"), "human")
    expect_start(check_protocol(text, 1), "STOP: broken")
    expect_equal(len(text.splitlines()), 2)


@pytest.mark.parametrize(
    ("raw", "safe"),
    [
        ("https://user:pw@host/x", "https://host/x"),
        ("https://user:p@s/w@host/x", "https://host/x"),
        ("https://user:p/w@host/x", "https://host/x"),
        ("https://token@host/x", "https://host/x"),
        # Malformed: the password or the token ends the host part too early.
        ("https://user:12/34@host/x", "https://host/x"),
        ("https://user:/p@host/x", "https://host/x"),
        ("https://user:1#a@host/x", "https://host/x"),
        ("https://user:?p@host/x", "https://host/x"),
        ("https://to/ken@host/x", "https://host/x"),
        ("https://first.last:pw@host/x", "https://host/x"),
        # A comma and a single quote are legal in a user name and a password.
        ("https://first.last:12,pw@host/x", "https://host/x"),
        ("https://first.last,x:pw@host/x", "https://host/x"),
        ("https://first.last:12',pw@host/x", "https://host/x"),
        ('https://u:"pw"@host/x', "https://host/x"),
        ('https://first.last:12",pw@host/x', "https://host/x"),
        ('https://first.last","pw@host/x', "https://host/x"),
        # JSON may escape a slash, once or more than once.
        (r'{"u":"https:\/\/u:pw@host\/x"}', '{"u":"https://host/x"}'),
        (r"https:\\\/\\\/u:pw@host\\\/x", "https://host/x"),
        (r"https\u003a\u002f\u002Fu:pw\u0040host/x", "https://host/x"),
        (r"https:\/\/a.b\/F@Local\/x", "https://a.b/F@Local/x"),
        ("https://a.b/x,https://u:pw@host/y", "https://a.b/x,https://host/y"),
        # An @ in a path is a feed view or a package scope, and names the real source.
        ("https://a.b/_packaging/Feed@Local/v3", "https://a.b/_packaging/Feed@Local/v3"),
        ("http://a.b:8080/@types/node", "http://a.b:8080/@types/node"),
        ("http://localhost:80/@types", "http://localhost:80/@types"),
        ("http://[::1]:80/a@b", "http://[::1]:80/a@b"),
        # A quote does not end the host, so harmless text can go too.
        ('{"u":"https://a.b:443","by":"x@c.d"}', '{"u":"https://c.d"}'),
        ('{"u":"https://a.b:443"}', '{"u":"https://a.b:443"}'),
        ('"https://a.b"', '"https://a.b"'),
        ('"https://a.b/v3","x@corp.com"', '"https://a.b/v3","x@corp.com"'),
        ("see https://host/x", "see https://host/x"),
        ("mail a@b.c", "mail a@b.c"),
        ("a \t b", "a b"),
    ],
)
def test_clean(raw: str, safe: str) -> None:
    expect_equal(pv.clean(raw), safe)


def test_clean_is_linear_on_a_long_run_of_backslashes() -> None:
    start = time.monotonic()
    pv.clean("\\" * 300_000)
    expect(time.monotonic() - start < CLEAN_LIMIT_SECONDS, "the escape pattern backtracks")


def test_clean_caps_a_long_value() -> None:
    expect_equal(len(pv.clean("x" * 9000)), pv.MAX_VALUE_CHARS)


@pytest.mark.parametrize("key", ["NEXT", "STOP", "lower", "A B", "", "A\n"])
def test_add_refuses_a_bad_key(key: str) -> None:
    with pytest.raises(ValueError, match="invalid result key"):
        _result().add(key, "v")


def test_terminal_rules() -> None:
    with pytest.raises(ValueError, match="undeclared"):
        _result().stop("other", 1)
    with pytest.raises(ValueError, match="exit code"):
        _result().stop("broken", 5)
    with pytest.raises(ValueError, match="next act"):
        _result().next("Bad Act")
    with pytest.raises(ValueError, match="already set"):
        _result().next("go").stop("broken", 1)
    with pytest.raises(ValueError, match="no terminal"):
        pv.render(_result(), "human")


@pytest.mark.parametrize("code", [0, 1, 2, 3, 4])
def test_json_envelope_carries_the_exit_code(code: int) -> None:
    result = _result()
    for value in ("a", "b", "c"):
        result.add("MANY", value)
    done = result.stop("broken", code, "why") if code else result.next("go")
    expect_equal(check_envelope(pv.render(done, "json"), code)["MANY"], ["a", "b", "c"])


@pytest.mark.parametrize("value", ["x" * 400, '"\\' * 200, "\u20ac" * 400])
@pytest.mark.parametrize("count", [60, 70, 500])
@pytest.mark.parametrize("fmt", ["human", "json"])
def test_oversized_output_spills_to_a_private_file(
    tmp_path: Path, value: str, count: int, fmt: str
) -> None:
    result = _result(tmp_path)
    for index in range(count):
        result.add("ROW", f"{index} {value}")
    text = pv.render(result.stop("broken", 1, value), fmt)
    if fmt == "human":
        check_protocol(text, 1)
        rows = text.splitlines()
    else:
        rows = [f"{k}: {v}" for k, v in check_envelope(text, 1).items()]
    path = tmp_path / next(row for row in rows if row.startswith("DETAIL_FILE: "))[13:]
    expect_equal(len(path.read_text(encoding="utf-8").splitlines()), count)
    expect_equal(path.stat().st_mode & 0o777, 0o600)


def test_sixty_lines_fit_without_a_detail_file(tmp_path: Path) -> None:
    result = _result(tmp_path)
    for index in range(59):
        result.add("ROW", index)
    text = pv.render(result.next("go"), "human")
    expect_equal(len(text.splitlines()), 60)
    expect("DETAIL_FILE" not in text, "DETAIL_FILE must not appear")


def test_detail_file_is_refused_through_a_symlink(tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (tmp_path / "root").mkdir()
    symlink_or_skip(tmp_path / "root" / ".project-toolkit", elsewhere)
    expect_equal(pv.write_detail("x", "text", tmp_path / "root"), "unavailable")
    expect_equal(list(elsewhere.iterdir()), [])


def test_detail_file_without_a_usable_root(tmp_path: Path) -> None:
    expect_equal(pv.write_detail("x", "text", None), "unavailable")
    (tmp_path / ".project-toolkit").write_text("a file", encoding="utf-8")
    expect_equal(pv.write_detail("x", "text", tmp_path), "unavailable")


def test_auto_is_json_when_captured(capsys: pytest.CaptureFixture[str]) -> None:
    expect_equal(pv.emit(_result().next("go"), "auto"), 0)
    expect_equal(check_envelope(capsys.readouterr().out, 0)["NEXT"], "go")


def test_auto_is_human_on_a_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdout.isatty", lambda: True, raising=False)
    expect_equal(pv.resolve_format("auto"), "human")


def test_clean_stays_linear_on_a_hostile_line() -> None:
    # The old pattern needed minutes for this line, longer than one call may run.
    started = time.monotonic()
    expect_equal(pv.clean("://" * 400_000, 20), "://://://://://:/...")
    expect(time.monotonic() - started < CLEAN_LIMIT_SECONDS, "clean() is not linear")


def test_clean_drops_a_password_that_holds_a_unicode_space() -> None:
    expect_equal(pv.clean("see https://u:a\u00a0b\x85c@host/x now"), "see https://host/x now")


def test_a_character_outside_the_code_page_keeps_the_terminal_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="cp1252", newline="\n"))
    result = _result()
    result.add("TITLE", "a \u2192 b")
    pv.emit(result.next("go"), "human")
    expect_equal(raw.getvalue().splitlines(), [b"TITLE: a ? b", b"NEXT: go"])
