"""Tests for model_watch_registry.py: registry, catalog, detection, metric paths (issue #8325)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_helpers import (
    REPO,
    catalog,
    corpus_entry,
    mwc,
    mwcat,
    mwr,
    no_fetch,
    registry_dict,
    write_registry,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from model_watch_registry import JsonObject


def test_valid_registry_parses(tmp_path: Path) -> None:
    reg = mwr.load_registry(write_registry(tmp_path, registry_dict()))
    expect_equal(reg.known_models, frozenset({"claude-opus-5-5"}))
    expect_equal(reg.corpora[0].args, ("--split", "heldout"))


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"catalog_url": "http://example.test/api.json"}, "https"),
        ({"corpora": [corpus_entry(runner="../evil.py")]}, "scripts/eval"),
        ({"corpora": [corpus_entry(runner="scripts/eval/sub/x.py")]}, "scripts/eval"),
        ({"corpora": [corpus_entry(prepare_fetch=["refs/heads/main; rm"])]}, "invalid entries"),
        ({"corpora": [corpus_entry(auto_run="yes")]}, "auto_run"),
        ({"corpora": [corpus_entry(metrics={"x": "a..b"})]}, "dotted"),
        ({"corpora": [corpus_entry(metrics={})]}, "non-empty"),
        ({"corpora": [corpus_entry(), corpus_entry()]}, "duplicate"),
        ({"corpora": [corpus_entry(corpus_id="Bad Id")]}, "slug"),
        ({"corpora": ["not an object"]}, "object"),
        ({"corpora": []}, "at least one"),
        ({"known_models": ["Claude Opus"]}, "invalid entries"),
        ({"known_models": "claude-opus-5-5"}, "list of strings"),
        ({"known_models": None}, "list of strings"),
        ({"corpora": [corpus_entry(error_paths=["a..b"])]}, "invalid entries"),
        ({"corpora": [corpus_entry(error_paths="aggregate.errors")]}, "list of strings"),
        ({"known_models": ["claude-opus-5-5\n"]}, "invalid entries"),
        ({"corpora": [corpus_entry(runner="scripts/eval/x.py\n")]}, "scripts/eval"),
        ({"corpora": [corpus_entry(corpus_id="ok\n")]}, "slug"),
        ({"corpora": [corpus_entry(metrics={"x": "a.b\n"})]}, "dotted"),
        ({"corpora": [corpus_entry(prepare_fetch=["refs/pull/1/head\n"])]}, "invalid entries"),
        ({"corpora": [corpus_entry(args=None)]}, "args must be a list of strings"),
        ({"corpora": [corpus_entry(auto_run=1)]}, "auto_run"),
        ({"providers": "anthropic"}, "providers must be a list"),
        ({"providers": [{"name": "a", "catalog_key": "a", "model_pattern": "("}]}, "compile"),
    ],
)
def test_invalid_registry_is_config_error(tmp_path: Path, change: JsonObject, message: str) -> None:
    with pytest.raises(mwr.WatchError, match=message) as info:
        mwr.load_registry(write_registry(tmp_path, registry_dict() | change))
    expect_equal(info.value.exit_code, mwr.EXIT_CONFIG)


def test_unreadable_registry_is_config_error(tmp_path: Path) -> None:
    bad = tmp_path / "registry.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(mwr.WatchError, match="cannot read") as info:
        mwr.load_registry(bad)
    expect_equal(info.value.exit_code, mwr.EXIT_CONFIG)


def test_registry_cli_reports_valid_and_invalid_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good = write_registry(tmp_path, registry_dict())
    expect_equal(mwr.main([str(good)]), 0)
    expect("1 corpora, 1 known models" in capsys.readouterr().out, "valid registry summary")
    bad = tmp_path / "bad.json"
    bad.write_text("[]", encoding="utf-8")
    expect_equal(mwr.main([str(bad)]), 2)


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


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({"a": {"b": 2}}, 2.0),
        ({"a": {"b": 0.5}}, 0.5),
        ({"a": {}}, None),
        ({"a": {"b": "1"}}, None),
        ({"a": {"b": False}}, None),
        ({"a": {"b": True}}, None),
        ({"a": {"b": None}}, None),
        ({"a": [1]}, None),
    ],
)
def test_metric_at_reads_only_numbers(data: JsonObject, expected: float | None) -> None:
    expect_equal(mwr.metric_at(data, "a.b"), expected)


def test_shipped_registry_loads_and_every_baseline_metric_resolves() -> None:
    reg = mwr.load_registry(REPO / mwr.DEFAULT_REGISTRY)
    for corpus in reg.corpora:
        expect((REPO / corpus.runner).is_file(), f"runner missing: {corpus.runner}")
        try:
            mwc.read_baseline(corpus, REPO)
        except mwr.CorpusError as exc:
            pytest.fail(f"{corpus.id}: {exc.reason}")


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


def test_provider_pattern_is_ascii_only(tmp_path: Path) -> None:
    provider = {"name": "a", "catalog_key": "a", "model_pattern": r"^claude-opus-\d+$"}
    reg = mwr.load_registry(write_registry(tmp_path, registry_dict(providers=[provider])))
    pattern = reg.providers[0].pattern
    expect(pattern.fullmatch("claude-opus-5") is not None, "ASCII digits match")
    expect(pattern.fullmatch("claude-opus-\u0665") is None, "Arabic-Indic digit refused")
    expect(pattern.fullmatch("claude-opus-5\n") is None, "trailing newline refused")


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


class FakeClock:
    """A clock that only moves when a fake read blocks."""

    def __init__(self) -> None:
        """Start at zero."""
        self._now = 0.0

    def __call__(self) -> float:
        """Read the time.

        Returns:
            The simulated time in seconds.
        """
        return self._now

    def advance(self, seconds: float) -> None:
        """Move the clock forward."""
        self._now += seconds


class FakeSock:
    """A socket that records each timeout set on it."""

    def __init__(self) -> None:
        """Start with no timeouts."""
        self._timeouts: list[float] = []

    @property
    def timeouts(self) -> list[float]:
        """Every timeout set so far, in order."""
        return self._timeouts

    def settimeout(self, value: float) -> None:
        """Record one timeout."""
        self._timeouts.append(value)


class FakeResponse:
    """A 200 response whose `read1` blocks for `step` seconds, then yields one byte."""

    status = 200

    def __init__(self, clock: FakeClock, step: float) -> None:
        """Bind the clock to advance and the blocking time per read."""
        self._clock = clock
        self._step = step
        self._reads = 0

    @property
    def reads(self) -> int:
        """How many times `read1` ran."""
        return self._reads

    def read1(self, amount: int) -> bytes:
        """Block, then return one byte.

        Returns:
            A single byte, or nothing when zero bytes are asked.
        """
        self._reads += 1
        self._clock.advance(self._step)
        return b"x" if amount else b""


class FakeConn:
    """A connection that answers with one endless response and records its close."""

    def __init__(self, clock: FakeClock, step: float) -> None:
        """Start open, with a socket and the response ready."""
        self._closed = False
        self._dialed: tuple[str, int | None, int] = ("", None, 0)
        self._line = ""
        self._sock = FakeSock()
        self._response = FakeResponse(clock, step)

    @property
    def sock(self) -> FakeSock:
        """The socket whose timeouts are recorded."""
        return self._sock

    @property
    def response(self) -> FakeResponse:
        """The endless response."""
        return self._response

    @property
    def closed(self) -> bool:
        """Whether `close` ran."""
        return self._closed

    @property
    def dialed(self) -> tuple[str, int | None, int]:
        """The host, port, and timeout this connection was made with."""
        return self._dialed

    @property
    def request_line(self) -> str:
        """The method, target, and sorted header names of the request."""
        return self._line

    def dial(self, host: str, port: int | None, timeout: int) -> None:
        """Record where the connection was made."""
        self._dialed = (host, port, timeout)

    def request(self, method: str, target: str, headers: dict[str, str]) -> None:
        """Record the request line."""
        self._line = f"{method} {target} {sorted(headers)}"

    def getresponse(self) -> FakeResponse:
        """Answer with the endless response.

        Returns:
            The response.
        """
        return self._response

    def close(self) -> None:
        """Record the close."""
        self._closed = True


def fake_connect(made: list[FakeConn], clock: FakeClock, step: float) -> Callable[..., FakeConn]:
    def connect(host: str, port: int | None, timeout: int) -> FakeConn:
        conn = FakeConn(clock, step)
        conn.dial(host, port, timeout)
        made.append(conn)
        return conn

    return connect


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


def test_parse_json_turns_hostile_input_into_value_error() -> None:
    for text in ("[" * 100_000, '{"a": ' + "9" * 5_000 + "}", "{"):
        with pytest.raises(ValueError, match=r".+"):
            mwr.parse_json(text)
    expect_equal(mwr.parse_json('{"a": [1]}'), {"a": [1]})


def test_shipped_error_paths_resolve_in_each_saved_baseline() -> None:
    reg = mwr.load_registry(REPO / mwr.DEFAULT_REGISTRY)
    with_paths = [corpus for corpus in reg.corpora if corpus.error_paths]
    carriers = {corpus.id for corpus in with_paths}
    expect(
        carriers >= {"code-review-catch-rate", "adr-review-catch-rate"}, f"error_paths: {carriers}"
    )
    for corpus in with_paths:
        baseline = mwr.parse_json((REPO / corpus.baseline).read_text(encoding="utf-8"))
        for path in corpus.error_paths:
            expect(
                mwr.metric_at(baseline, path) == 0,
                f"{corpus.id}: {path} is a count in the baseline",
            )


@pytest.mark.parametrize("body", [b"[" * 100_000, b'{"a": ' + b"9" * 5_000 + b"}"])
def test_hostile_json_is_catalog_unavailable(body: bytes) -> None:
    with pytest.raises(mwr.WatchError, match="UNAVAILABLE") as info:
        mwcat.load_catalog("https://x.test/a.json", fetch=lambda _url: body)
    expect_equal(info.value.exit_code, mwr.EXIT_EXTERNAL)
