"""Tests for the gateway row of the billing preflight (issue #7739).

A run on the `claude-subscription` cell goes through a gateway when both halves
of the pair are exported, so the preflight must say so before the money moves.
It names the host and tests the token by name only.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, MutableMapping
from typing import Any

import pytest

from tests.eval import test_eval_billing_matrix_cli as preflight
from tests.eval._gateway_test_support import GATEWAY_TOKEN, clear_claude_env, export_gateway
from tests.lib.expectations import expect, expect_equal

_suite: Any = preflight
cli = _suite.cli

CLAUDE_CELL = ["--harness", "claude", "--billing", "subscription"]


@pytest.fixture
def pair(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    clear_claude_env(monkeypatch)
    monkeypatch.setattr(cli.shutil, "which", lambda name: f"/usr/bin/{name}")
    return export_gateway(monkeypatch)


def _row(capsys: pytest.CaptureFixture[str], *argv: str) -> dict:
    expect_equal(cli.main(["--json", *(argv or CLAUDE_CELL)]), cli.EXIT_OK)
    out = capsys.readouterr().out
    expect(GATEWAY_TOKEN not in out, "GATEWAY_TOKEN is in out")
    row: dict = json.loads(out)["cells"][0]
    return row


@pytest.mark.usefixtures("pair")
def test_a_full_pair_is_ready_and_names_the_host(capsys: pytest.CaptureFixture[str]) -> None:
    row = _row(capsys)

    expect_equal(row["readiness"], cli.READY)
    expect_equal(row["payer"], "gateway")
    expect_equal(row["gateway_host"], "127.0.0.1:8319")
    expect_equal(row["billing"], "subscription")


def test_the_text_table_names_the_host_and_no_token(
    pair: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pair.setenv("ANTHROPIC_BASE_URL", "http://user:pw-secret@127.0.0.1:8319/tenant-secret")

    expect_equal(cli.main(CLAUDE_CELL), cli.EXIT_OK)

    text = capsys.readouterr().out
    expect(
        "gateway at 127.0.0.1:8319 decides who pays" in text,
        '"gateway at 127.0.0.1:8319 decides who pays" is missing from text',
    )
    expect(GATEWAY_TOKEN not in text, "GATEWAY_TOKEN is in text")
    expect("secret" not in text, '"secret" is in text')


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ANTHROPIC_BASE_URL", None),
        ("ANTHROPIC_BASE_URL", "  "),
        ("ANTHROPIC_AUTH_TOKEN", None),
    ],
)
def test_half_a_pair_is_not_a_gateway(
    pair: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], name: str, value: str | None
) -> None:
    if value is None:
        pair.delenv(name)
    else:
        pair.setenv(name, value)

    row = _row(capsys)

    expect_equal(row["readiness"], cli.UNKNOWN)
    expect_equal(row["payer"], "subscription")
    expect(row["gateway_host"] is None, 'row["gateway_host"] is not None')


@pytest.mark.parametrize("url", ["127.0.0.1:8319", "ftp://hub.example", "http://bad host:80"])
def test_a_url_the_run_refuses_is_not_ready(
    pair: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], url: str
) -> None:
    pair.setenv("ANTHROPIC_BASE_URL", url)

    row = _row(capsys)

    expect_equal(row["readiness"], cli.NOT_READY)
    expect(
        "http:// or https://" in str(row["missing"]),
        '"http:// or https://" is missing from str(row["missing"])',
    )


@pytest.mark.usefixtures("pair")
def test_no_other_cell_reads_the_pair(capsys: pytest.CaptureFixture[str]) -> None:
    row = _row(capsys, "--harness", "claude", "--billing", "api")

    expect_equal(row["payer"], "api")
    expect(row["gateway_host"] is None, 'row["gateway_host"] is not None')


class _TokenGuard(MutableMapping[str, str]):
    """An environment that fails the test when anything reads the token."""

    def __init__(self, real: MutableMapping[str, str]) -> None:
        self._real = real

    def __getitem__(self, key: str) -> str:
        expect(key != "ANTHROPIC_AUTH_TOKEN", "the preflight read the token value")
        return self._real[key]

    def __contains__(self, key: object) -> bool:
        return key in self._real

    def __setitem__(self, key: str, value: str) -> None:
        self._real[key] = value

    def __delitem__(self, key: str) -> None:
        del self._real[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._real)

    def __len__(self) -> int:
        return len(self._real)


def test_the_token_value_is_never_read(
    pair: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pair.setattr(cli.os, "environ", _TokenGuard(cli.os.environ))

    expect_equal(_row(capsys)["payer"], "gateway")
