"""What the gateway check tells the operator, and how often."""

from __future__ import annotations

import http.client
import socket
import ssl
import sys
from concurrent.futures import ThreadPoolExecutor
from email.message import Message
from types import SimpleNamespace
from typing import TYPE_CHECKING
from urllib.error import HTTPError, URLError

import pytest

from tests.eval import test_claude_gateway_reachable as reachable
from tests.eval._gateway_test_support import load_prompt_change
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from urllib.request import Request

gateway = sys.modules["eval_transport.gateway_check"]

hub_env = reachable.hub_env


def _fail_with(monkeypatch: pytest.MonkeyPatch, fault: Exception) -> None:
    def opened(_request: Request, **_timeout: float) -> None:
        raise fault

    monkeypatch.setattr(gateway, "build_opener", lambda *_: SimpleNamespace(open=opened))


def _wrong_version() -> ssl.SSLError:
    # A TLS client raises this when the peer speaks plain HTTP.
    fault = ssl.SSLError(1, "wrong version number")
    fault.reason = "WRONG_VERSION_NUMBER"
    return fault


@pytest.mark.parametrize(
    ("fault", "words"),
    [
        (URLError(ConnectionRefusedError(111, "refused")), "connection refused"),
        (URLError(socket.gaierror(-2, "unknown")), "unknown host name"),
        (URLError(TimeoutError("timed out")), "it sent no full reply"),
        (URLError(_wrong_version()), "the TLS handshake failed"),
        (URLError(OSError(113, "no route")), "connection failed"),
        (
            http.client.RemoteDisconnected("closed"),
            "it closed the connection without a reply",
        ),
        (http.client.BadStatusLine("SSH-2.0"), "its reply was not HTTP"),
    ],
)
def test_the_error_names_the_kind_of_fault(
    hub_env: pytest.MonkeyPatch, fault: Exception, words: str
) -> None:
    _fail_with(hub_env, fault)

    with pytest.raises(gateway.GatewayUnusableError) as excinfo:
        gateway.require_reachable_gateway()

    expect(f"within 5s ({words})." in str(excinfo.value), f"not named: {excinfo.value}")


@pytest.mark.parametrize(
    ("scheme", "fault"),
    [
        ("http", HTTPError("http://hub.example", 407, "u:proxy-secret", Message(), None)),
        ("https", URLError(OSError("Tunnel connection failed: 407 u:proxy-secret"))),
    ],
)
def test_the_error_gives_the_proxy_status_and_no_proxy_text(
    hub_env: pytest.MonkeyPatch, scheme: str, fault: Exception
) -> None:
    hub_env.setenv("ANTHROPIC_BASE_URL", f"{scheme}://hub.example")
    hub_env.setenv(f"{scheme.upper()}_PROXY", "http://u:proxy-secret@proxy.example:3128")
    _fail_with(hub_env, fault)

    with pytest.raises(gateway.GatewayUnusableError, match="the proxy sent HTTP 407") as excinfo:
        gateway.require_reachable_gateway()

    expect("proxy-secret" not in str(excinfo.value), "the error quotes the proxy text")


def test_a_reverse_proxy_status_is_the_gateway_reply(hub_env: pytest.MonkeyPatch) -> None:
    """Without a forward proxy a 502 comes from the URL itself. The CLI reports the rest."""
    kept: dict[tuple[str, bool], str | None] = {}
    hub_env.setattr(gateway, "_FAULTS", kept)
    _fail_with(hub_env, HTTPError("http://hub.example", 502, "bad gateway", Message(), None))

    gateway.require_reachable_gateway()

    expect_equal(list(kept.values()), [None])


def test_many_threads_print_one_cause(
    hub_env: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    hub_env.setattr(gateway, "_fault", lambda *_: "connection refused")

    def call(_index: int) -> str:
        with pytest.raises(gateway.GatewayUnusableError) as excinfo:
            gateway.require_reachable_gateway()
        return str(excinfo.value)

    with ThreadPoolExecutor(8) as pool:
        raised = set(pool.map(call, range(24)))

    expect_equal(len(raised), 1)
    expect_equal(capsys.readouterr().err, f"ERROR: {raised.pop()}\n")


def test_a_second_cause_is_printed_too(
    hub_env: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for url in ("hub.example", "http://hub.example"):
        hub_env.setenv("ANTHROPIC_BASE_URL", url)
        hub_env.setattr(gateway, "_fault", lambda *_: "connection refused")
        with pytest.raises(gateway.GatewayUnusableError):
            gateway.require_reachable_gateway()

    said = capsys.readouterr().err.splitlines()
    expect_equal(["not a usable URL" in line for line in said], [True, False])


def test_the_behavior_eval_reads_a_dead_hub_as_an_outage(hub_env: pytest.MonkeyPatch) -> None:
    """`_is_provider_outage` matches on words, so the message must keep them."""
    hub_env.setattr(gateway, "_fault", lambda *_: "connection refused")

    with pytest.raises(gateway.GatewayUnusableError) as excinfo:
        gateway.require_reachable_gateway()

    expect(load_prompt_change()._is_provider_outage(excinfo.value), "not read as an outage")
