"""The host in a report is the host the provider factory sends requests to.

`endpoint_hosts` cannot import `_providers`, which loads vendor SDKs. These
tests hold the two to one rule for each cell whose base URL a variable sets.
"""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from tests.eval._gateway_test_support import load_prompt_change
from tests.eval.test_providers import _providers
from tests.lib.expectations import expect, expect_equal

load_prompt_change()
transport = sys.modules["_transport_record"]
hosts = sys.modules["eval_transport.endpoint_hosts"]


@pytest.mark.parametrize(
    ("cell", "name", "value"),
    [
        ("openai", "OPENAI_BASE_URL", None),
        ("openai", "OPENAI_BASE_URL", ""),
        ("openai", "OPENAI_BASE_URL", "   "),
        ("openai", "OPENAI_BASE_URL", " https://proxy.example.test:8443/v1 "),
        ("copilot-api", "COPILOT_API_BASE_URL", " https://copilot.example.test/v1 "),
    ],
)
def test_the_record_names_the_host_the_factory_uses(
    monkeypatch: pytest.MonkeyPatch, cell: str, name: str, value: str | None
) -> None:
    monkeypatch.delenv(name, raising=False)
    if value is not None:
        monkeypatch.setenv(name, value)

    monkeypatch.setattr(_providers, "_OpenAICompatibleProvider", SimpleNamespace)

    # With the variable unset the factory gives no URL, and the SDK uses its own.
    used = _providers.resolve_provider(cell).base_url or "https://api.openai.com/v1"

    expect_equal(transport.transport_record(provider=cell)["endpoint_host"], hosts.url_host(used))


def test_a_cell_the_factory_refuses_has_no_host(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COPILOT_API_BASE_URL", " ")

    with pytest.raises(RuntimeError, match="no default endpoint"):
        _providers.resolve_provider("copilot-api")

    record = transport.transport_record(provider="copilot-api")
    expect(record["endpoint_host"] is None, "a refused cell names a host")
