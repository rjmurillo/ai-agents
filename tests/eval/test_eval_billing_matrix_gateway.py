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
from tests.eval._gateway_test_support import GATEWAY_TOKEN, GATEWAY_URL

_suite: Any = preflight
cli = _suite.cli
#: Autouse in that module: it clears the credential names before each test.
_clean_environment = _suite._clean_environment

CLAUDE_CELL = ["--harness", "claude", "--billing", "subscription"]


@pytest.fixture
def pair(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    monkeypatch.setattr(cli.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", GATEWAY_URL)
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", GATEWAY_TOKEN)
    return monkeypatch


def _row(capsys: pytest.CaptureFixture[str], *argv: str) -> dict[str, Any]:
    assert cli.main(["--json", *(argv or CLAUDE_CELL)]) == cli.EXIT_OK
    out = capsys.readouterr().out
    assert GATEWAY_TOKEN not in out
    row: dict[str, Any] = json.loads(out)["cells"][0]
    return row


def test_a_full_pair_is_ready_and_names_the_host(
    pair: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    row = _row(capsys)

    assert row["readiness"] == cli.READY
    assert row["payer"] == "gateway"
    assert row["gateway_host"] == "127.0.0.1:8319"
    assert row["billing"] == "subscription"


def test_the_text_table_names_the_host_and_no_token(
    pair: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pair.setenv("ANTHROPIC_BASE_URL", "http://user:pw-secret@127.0.0.1:8319/tenant-secret")

    assert cli.main(CLAUDE_CELL) == cli.EXIT_OK

    text = capsys.readouterr().out
    assert "gateway at 127.0.0.1:8319 decides who pays" in text
    assert GATEWAY_TOKEN not in text
    assert "secret" not in text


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

    assert row["readiness"] == cli.UNKNOWN
    assert row["payer"] == "subscription"
    assert row["gateway_host"] is None


@pytest.mark.parametrize("url", ["127.0.0.1:8319", "ftp://hub.example", "http://bad host:80"])
def test_a_url_the_run_refuses_is_not_ready(
    pair: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], url: str
) -> None:
    pair.setenv("ANTHROPIC_BASE_URL", url)

    row = _row(capsys)

    assert row["readiness"] == cli.NOT_READY
    assert "http:// or https://" in str(row["missing"])


def test_no_other_cell_reads_the_pair(
    pair: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    row = _row(capsys, "--harness", "claude", "--billing", "api")

    assert row["payer"] == "api"
    assert row["gateway_host"] is None


class _TokenGuard(MutableMapping[str, str]):
    """An environment that fails the test when anything reads the token."""

    def __init__(self, real: MutableMapping[str, str]) -> None:
        self._real = real

    def __getitem__(self, key: str) -> str:
        assert key != "ANTHROPIC_AUTH_TOKEN", "the preflight read the token value"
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

    assert _row(capsys)["payer"] == "gateway"
