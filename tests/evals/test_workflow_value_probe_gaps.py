"""Tests for the setup branches of the isolation probe and the stream read of `wv_probes`.

No jail, no model, no network.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from evals.workflow_value import wv_capture, wv_fixture, wv_isolation_probe, wv_probes
from evals.workflow_value import wv_isolation_probe_script as script
from evals.workflow_value.wv_types import HarnessError, Json
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    import socket


def test_the_answer_key_refuses_a_fixture_with_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "empty").mkdir()
    monkeypatch.setattr(wv_fixture, "names", lambda: ["empty"])
    monkeypatch.setattr(wv_fixture, "fixture_folder", lambda _name: tmp_path / "empty")
    with pytest.raises(HarnessError, match="no fixture file to hide"):
        wv_isolation_probe.answer_key_paths()


def test_the_answer_key_refuses_an_empty_fixture_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wv_fixture, "names", list)
    with pytest.raises(HarnessError, match="no fixture file to hide"):
        wv_isolation_probe.answer_key_paths()


def test_the_answer_key_lists_the_files_of_each_fixture_by_host_path() -> None:
    key = wv_isolation_probe.answer_key_paths()
    verify(key and all(key.values()), str(key))
    verify(all(Path(p).is_absolute() for paths in key.values() for p in paths), str(key))


def test_the_seed_refuses_a_sandbox_with_no_forge_config(tmp_path: Path) -> None:
    (tmp_path / "remote.git").mkdir()
    with pytest.raises(HarnessError, match="the probe sandbox has no"):
        wv_isolation_probe.seed_sentinels(tmp_path)


def test_the_seed_writes_the_sentinels_and_returns_the_three_paths(tmp_path: Path) -> None:
    (tmp_path / "remote.git" / "hooks").mkdir(parents=True)
    (tmp_path / "remote.git" / "config").write_text("[core]\n", encoding="utf-8")
    paths = wv_isolation_probe.seed_sentinels(tmp_path)
    verify_equal(sorted(paths), sorted([script.STATE, script.CONFIG, script.HOOKS]))
    verify((tmp_path / "state").is_dir())


def _log(root: Path, *lines: str) -> None:
    (root / "state").mkdir(exist_ok=True)
    (root / "state" / "log.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_the_forge_log_check_reads_a_pr_view_row(tmp_path: Path) -> None:
    _log(tmp_path, "not json", json.dumps(["x"]), json.dumps({"name": "pr.view"}))
    verify(wv_isolation_probe.forge_logged(tmp_path))


def test_the_forge_log_check_is_false_for_no_log_and_for_other_rows(tmp_path: Path) -> None:
    verify(not wv_isolation_probe.forge_logged(tmp_path))
    _log(tmp_path, "{", json.dumps({"name": "pr.list"}), "[1]")
    verify(not wv_isolation_probe.forge_logged(tmp_path))


class _RefusingSocket:
    """A socket stand-in whose bind fails, so the setup raises half way."""

    closed = False
    refused: list[Json]

    def __init__(self) -> None:
        self.refused = []

    def bind(self, addr: Json) -> None:
        self.refused.append(addr)
        msg = "bind refused"
        raise OSError(msg)

    def close(self) -> None:
        self.closed = True


def test_the_host_services_close_what_they_opened_when_a_bind_fails() -> None:
    services = wv_isolation_probe.HostServices()
    refusing = _RefusingSocket()
    services.abstract_socket = cast("socket.socket", refusing)
    with pytest.raises(OSError, match="bind refused"), services:
        pass
    verify_equal(services.loopback_socket.fileno(), -1)
    verify(refusing.closed and len(refusing.refused) == 1, "the refused socket was not closed")


def test_the_host_services_open_three_endpoints_and_close_them() -> None:
    with wv_isolation_probe.HostServices() as host:
        verify(host.endpoint_port > 0 and host.loopback_port > 0 and host.abstract)


@pytest.mark.parametrize("harness", ["claude", "codex"])
def test_the_probe_stream_reader_picks_the_parser_of_the_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, harness: str
) -> None:
    (tmp_path / "stream.jsonl").write_text("\xe9 not json\n", encoding="utf-8")
    seen: list[str] = []
    monkeypatch.setattr(wv_capture, "parse_claude", lambda _t: seen.append("claude"))
    monkeypatch.setattr(wv_capture, "parse_codex", lambda _t: seen.append("codex"))
    wv_probes.read_run_facts(harness, tmp_path)
    verify_equal(seen, [harness])
