"""Tests for model_watch_catalog.py: the catalog reader, its limits, and new-model detection."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_fakes import FakeClock, FakeConn, fake_connect
from tests.eval.model_watch_helpers import (
    catalog,
    mwcat,
    mwr,
    no_fetch,
    registry_dict,
    write_registry,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path


def test_https_source_uses_fetch() -> None:
    expect_equal(
        mwcat.load_catalog("https://x.test/a.json", fetch=lambda _url: b'{"a": {}}'), {"a": {}}
    )


def test_fetch_error_is_unavailable_not_empty() -> None:
    def boom(url: str) -> bytes:
        raise OSError(url)

    with pytest.raises(mwr.WatchError, match="UNAVAILABLE") as info:
        mwcat.load_catalog("https://x.test/a.json", fetch=boom)
    expect_equal(info.value.exit_code, mwr.EXIT_EXTERNAL)


def test_non_https_scheme_is_refused() -> None:
    with pytest.raises(mwr.WatchError, match="https"):
        mwcat.load_catalog("http://x.test/a.json", fetch=no_fetch)


def test_fetch_url_refuses_plain_http() -> None:
    with pytest.raises(mwr.WatchError, match="must be https"):
        mwcat.fetch_url("http://x.test/a.json")


@pytest.mark.parametrize("body", [b"not json", b"[1, 2]", b"\xff\xfe"])
def test_malformed_body_is_external_error(body: bytes) -> None:
    with pytest.raises(mwr.WatchError):
        mwcat.load_catalog("https://x.test/a.json", fetch=lambda _url: body)


def test_oversized_body_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mwcat, "MAX_CATALOG_BYTES", 4)
    with pytest.raises(mwr.WatchError, match="larger"):
        mwcat.load_catalog("https://x.test/a.json", fetch=lambda _url: b'{"a": 1}')


def test_detect_returns_new_ids_in_the_family_oldest_first(tmp_path: Path) -> None:
    data = catalog(
        **{
            "claude-opus-5-5": "2026-09-22",
            "claude-sonnet-5-6": "2026-12-21",
            "claude-haiku-5-6": "2026-12-01",
            "claude-haiku-4-5-20251001": "2025-10-15",
            "claude-instant-2": "2026-12-22",
            "claude-opus-5-6;rm": "2026-12-22",
        }
    )
    found = mwcat.detect(
        mwr.load_registry(write_registry(tmp_path, registry_dict())), data, handled=set()
    )
    expect_equal([m.model for m in found], ["claude-haiku-5-6", "claude-sonnet-5-6"])
    expect_equal(found[0].name, "CLAUDE-HAIKU-5-6")


def test_detect_skips_models_with_a_watch_issue(tmp_path: Path) -> None:
    reg = mwr.load_registry(write_registry(tmp_path, registry_dict()))
    expect_equal(
        mwcat.detect(
            reg, catalog(**{"claude-opus-5-6": "2026-12-21"}), handled={"claude-opus-5-6"}
        ),
        [],
    )


def test_detect_fails_closed_on_a_missing_provider(tmp_path: Path) -> None:
    reg = mwr.load_registry(write_registry(tmp_path, registry_dict()))
    with pytest.raises(mwr.WatchError, match="no models"):
        mwcat.detect(reg, {"openai": {"models": {"gpt-6": {}}}}, handled=set())


def test_a_trailing_newline_or_non_ascii_digit_is_not_a_model_id(tmp_path: Path) -> None:
    reg = mwr.load_registry(write_registry(tmp_path, registry_dict()))
    data = catalog(
        **{
            "claude-opus-9\n": "2026-12-22",
            "claude-opus-\u0665": "2026-12-22",
            "claude-opus-5-\u0666": "2026-12-22",
            "claude-sonnet-5-6": "2026-12-21",
        }
    )
    found = mwcat.detect(reg, data, handled=set())
    expect_equal([m.model for m in found], ["claude-sonnet-5-6"])
    expect(mwr.MODEL_ID_RE.fullmatch("claude-opus-9\n") is None, "newline refused")


def test_release_date_is_kept_only_when_it_is_a_plain_date(tmp_path: Path) -> None:
    reg = mwr.load_registry(write_registry(tmp_path, registry_dict()))
    models = {
        "claude-haiku-5-6": {"release_date": "2026-12-01"},
        "claude-opus-5-6": {"release_date": "@octocat x"},
        "claude-sonnet-5-6": {"release_date": "2026-12-21\n# x"},
        "claude-sonnet-5-7": {"release_date": "\uff12\uff10\uff12\uff16-12-21"},
        "claude-sonnet-5-8": {"release_date": 20261221},
    }
    found = mwcat.detect(reg, {"anthropic": {"models": models}}, handled=set())
    dates = {m.model: m.release_date for m in found}
    expect_equal(dates["claude-haiku-5-6"], "2026-12-01")
    expect_equal({d for m, d in dates.items() if m != "claude-haiku-5-6"}, {"unknown"})
    expect_equal(found[0].model, "claude-haiku-5-6")


def test_catalog_read_stops_at_the_deadline_when_a_read_blocks() -> None:
    clock = FakeClock()
    made: list[FakeConn] = []
    connect = fake_connect(made, clock, step=100)
    with pytest.raises(mwr.WatchError, match="deadline") as info:
        mwcat.fetch_url("https://x.test/a.json", clock=clock, connect=connect)
    expect_equal(info.value.exit_code, mwr.EXIT_EXTERNAL)
    expect_equal([conn.closed for conn in made], [True])
    expect_equal(made[0].response.reads, 2)
    expect_equal(made[0].sock.timeouts, [mwcat.CATALOG_TIMEOUT_S, 20])


def test_catalog_read_inside_the_deadline_stops_at_the_size_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(mwcat, "MAX_CATALOG_BYTES", 5)
    clock = FakeClock()
    made: list[FakeConn] = []
    body = mwcat.fetch_url(
        "https://x.test/a.json", clock=clock, connect=fake_connect(made, clock, 0)
    )
    expect_equal(body, b"xxxxxx")
    expect(made[0].request_line.startswith("GET /a.json"), "the request line is built")
    expect_equal(made[0].dialed, ("x.test", None, mwcat.CATALOG_TIMEOUT_S))


def test_socket_timeout_never_drops_below_a_tenth_of_a_second() -> None:
    clock = FakeClock()
    made: list[FakeConn] = []
    connect = fake_connect(made, clock, step=119.95)
    with pytest.raises(mwr.WatchError, match="deadline"):
        mwcat.fetch_url("https://x.test/a.json", clock=clock, connect=connect)
    expect_equal(made[0].sock.timeouts, [mwcat.CATALOG_TIMEOUT_S, 0.1])


@pytest.mark.parametrize("body", [b"[" * 100_000, b'{"a": ' + b"9" * 5_000 + b"}"])
def test_hostile_json_is_catalog_unavailable(body: bytes) -> None:
    with pytest.raises(mwr.WatchError, match="UNAVAILABLE") as info:
        mwcat.load_catalog("https://x.test/a.json", fetch=lambda _url: body)
    expect_equal(info.value.exit_code, mwr.EXIT_EXTERNAL)


@pytest.mark.parametrize("status", [301, 404, 503])
def test_a_catalog_status_other_than_200_is_an_external_error(status: int) -> None:
    clock = FakeClock()
    made: list[FakeConn] = []
    connect = fake_connect(made, clock, 0, status)
    with pytest.raises(mwr.WatchError, match=f"HTTP {status}") as info:
        mwcat.fetch_url("https://x.test/a.json", clock=clock, connect=connect)
    expect_equal(info.value.exit_code, mwr.EXIT_EXTERNAL)
    expect_equal([conn.closed for conn in made], [True])
    expect_equal(made[0].response.reads, 0)
