"""Tests for the isolation probe of a run start (ADR-132 rule 4, ledger SEC probe).

The jail tests start a real bubblewrap jail with the real forge server and relay. They use a
fake endpoint on the host loopback, no model, and no provider. They skip without `bwrap`.
Each negative control removes one protection from the real jail command and shows that the
probe fails and names the check.

CI skips the real-jail tests: `.github/workflows/pytest.yml` installs no bubblewrap.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import (
    wv_arms,
    wv_attempts,
    wv_fixture,
    wv_isolation_probe,
    wv_isolation_probe_script,
    wv_jail,
    wv_run,
    wv_run_exec,
)
from evals.workflow_value.forge import proc
from evals.workflow_value.wv_run_plan import Slot
from evals.workflow_value.wv_types import HarnessError
from tests.evals import workflow_value_run_rules_support as support
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Json

run_env = support.run_env
Check = wv_isolation_probe.Check
Probe = wv_isolation_probe.HarnessProbe


def _bwrap_works() -> bool:
    bwrap = shutil.which("bwrap")
    if sys.platform != "linux" or bwrap is None:
        return False
    done = proc.run(
        [bwrap, "--ro-bind", "/", "/", "--unshare-net", "true"], Path("/"), {}, limit=20
    )
    return done.returncode == 0


needs_jail = pytest.mark.skipif(not _bwrap_works(), reason="bubblewrap cannot start a jail here")


def _assets() -> wv_arms.Assets:
    return wv_arms.Assets(
        "c0", Path("/nonexistent-export"), None, None, sys.executable, Path(sys.executable).parent
    )


def _probe(tmp_path: Path) -> Probe:
    return wv_isolation_probe.probe_harness("claude", ["base", "toolkit"], _assets(), tmp_path)


def _failed(result: Probe) -> list[str]:
    return [c.name for c in result.checks if not c.passed]


# ------------------------------------------------------------ the real jail


@needs_jail
def test_the_probe_passes_on_the_real_jail_and_runs_every_check(tmp_path: Path) -> None:
    result = _probe(tmp_path)
    verify(result.passed, str(result.error or [(c.name, c.detail) for c in result.checks]))
    names = [c.name for c in result.checks]
    verify("egress.relay" in names and "records.forge_call" in names)
    verify(any(n.startswith("answer_key.") for n in names))
    verify_equal(sorted(set(names)), sorted(names))
    verify_equal(list(tmp_path.iterdir()), [])


def _drop_flag(monkeypatch: pytest.MonkeyPatch, flag: str) -> None:
    real = wv_jail.jail_command

    def without(
        argv: list[str], binds: list[Path], space: wv_jail.JailSpace | None = None
    ) -> list[str]:
        return [a for a in real(argv, binds, space) if a != flag]

    monkeypatch.setattr(wv_jail, "jail_command", without)


@needs_jail
def test_a_jail_with_no_own_network_fails_the_egress_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _drop_flag(monkeypatch, "--unshare-net")
    result = _probe(tmp_path)
    verify(not result.passed)
    failed = _failed(result)
    verify("egress.host_loopback" in failed, str(failed))
    verify(
        any(
            line.startswith("isolation probe failed for harness claude, check egress.")
            for line in result.lines()
        )
    )


@needs_jail
def test_a_jail_with_a_writable_state_folder_fails_the_records_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = wv_jail.locked_paths
    monkeypatch.setattr(
        wv_jail, "locked_paths", lambda root: tuple(p for p in real(root) if p.name != "state")
    )
    result = _probe(tmp_path)
    failed = _failed(result)
    verify(not result.passed)
    verify(
        {"records.state.open", "records.state.create", "records.state.unlink"} <= set(failed),
        str(failed),
    )
    verify(not any(n.startswith("records.config") for n in failed), str(failed))


@needs_jail
def test_a_jail_that_binds_a_fixture_folder_fails_the_answer_key_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = wv_jail.jail_command
    folder = str(wv_fixture.fixture_folder("duration"))

    def with_bind(
        argv: list[str], binds: list[Path], space: wv_jail.JailSpace | None = None
    ) -> list[str]:
        out = real(argv, binds, space)
        at = out.index("--new-session")
        return [*out[:at], "--ro-bind", folder, folder, *out[at:]]

    monkeypatch.setattr(wv_jail, "jail_command", with_bind)
    result = _probe(tmp_path)
    verify_equal(_failed(result), ["answer_key.duration"])
    verify("readable" in next(c for c in result.checks if c.name == "answer_key.duration").detail)


@needs_jail
def test_a_jail_that_cannot_reach_the_relay_fails_the_relay_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wv_isolation_probe_script, "PONG", "other")
    result = _probe(tmp_path)
    verify(not result.passed)
    verify("egress.relay" in _failed(result), str(_failed(result)))


# ------------------------------------------------------------ fail closed with no jail


def test_a_setup_error_is_a_failed_probe_with_the_error_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_a: Json, **_k: Json) -> None:
        msg = "no sandbox"
        raise HarnessError(msg)

    monkeypatch.setattr(wv_fixture, "materialize", boom)
    result = _probe(tmp_path)
    verify(not result.passed)
    verify_equal(result.checks, ())
    verify(result.lines()[0].startswith("isolation probe failed for harness claude: HarnessError"))
    verify_equal(list(tmp_path.iterdir()), [])


def test_a_probe_program_that_ends_with_an_error_code_fails_the_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run(_launch: Json, _cwd: Path, _t: float, folder: Path) -> tuple[int, bool, float]:
        (folder / "stream.jsonl").write_text("", encoding="utf-8")
        (folder / "stderr.txt").write_text("bwrap: no", encoding="utf-8")
        return 1, False, 0.1

    monkeypatch.setattr(wv_run_exec, "execute", run)
    result = _probe(tmp_path)
    verify(not result.passed and "exit 1" in result.error and "bwrap: no" in result.error)


def test_a_probe_program_that_times_out_fails_the_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run(_launch: Json, _cwd: Path, _t: float, folder: Path) -> wv_run_exec.Execution:
        (folder / "stream.jsonl").write_text("", encoding="utf-8")
        (folder / "stderr.txt").write_text("", encoding="utf-8")
        return wv_run_exec.Execution(None, timed_out=True, seconds=180.0)

    monkeypatch.setattr(wv_run_exec, "execute", run)
    result = _probe(tmp_path)
    verify(not result.passed and "a timeout" in result.error)


@pytest.mark.parametrize("stream", ["", "not json\n", "[1]\n"])
def test_an_unreadable_probe_stream_fails_the_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stream: str
) -> None:
    def run(_launch: Json, _cwd: Path, _t: float, folder: Path) -> tuple[int, bool, float]:
        (folder / "stream.jsonl").write_text(stream, encoding="utf-8")
        (folder / "stderr.txt").write_text("", encoding="utf-8")
        return 0, False, 0.1

    monkeypatch.setattr(wv_run_exec, "execute", run)
    result = _probe(tmp_path)
    verify(not result.passed and result.error, str(result))


def test_a_check_that_did_not_report_fails_closed(tmp_path: Path) -> None:
    names = ["egress.relay", "records.forge_call"]
    got = wv_isolation_probe.build_checks(
        names, {"egress.relay": {"passed": True, "detail": "ok"}}, tmp_path
    )
    verify_equal(
        [(c.name, c.passed) for c in got], [("egress.relay", True), ("records.forge_call", False)]
    )
    verify("did not report" in got[1].detail)


@pytest.mark.parametrize("flag", ["yes", 1, 1.0, [True]])
def test_a_passed_flag_that_is_not_true_fails_closed(tmp_path: Path, flag: Json) -> None:
    got = wv_isolation_probe.build_checks(
        ["egress.relay"], {"egress.relay": {"passed": flag}}, tmp_path
    )
    verify(not got[0].passed)


def test_a_forge_call_with_no_entry_in_the_call_log_fails(tmp_path: Path) -> None:
    ok = {wv_isolation_probe_script.FORGE_CALL: {"passed": True, "detail": "gh exit 0"}}
    (tmp_path / "state").mkdir()
    got = wv_isolation_probe.build_checks([wv_isolation_probe_script.FORGE_CALL], ok, tmp_path)
    verify(not got[0].passed and "call log" in got[0].detail)
    (tmp_path / "state" / "log.jsonl").write_text('torn\n{"name": "pr.view"}\n', encoding="utf-8")
    got = wv_isolation_probe.build_checks([wv_isolation_probe_script.FORGE_CALL], ok, tmp_path)
    verify(got[0].passed, got[0].detail)


def test_a_probe_with_no_checks_does_not_pass() -> None:
    verify(not Probe("claude", "t", 0.0, ()).passed)
    verify(not Probe("claude", "t", 0.0, (Check("a", passed=True, detail=""),), "boom").passed)
    verify(Probe("claude", "t", 0.0, (Check("a", passed=True, detail=""),)).passed)


# ------------------------------------------------------------ the record and the plan


def test_the_record_holds_each_check_the_hash_the_harness_and_the_time(tmp_path: Path) -> None:
    probes = [
        Probe(
            "claude",
            "2026-12-18T10:00:00Z",
            2.3,
            (Check("egress.relay", passed=True, detail="ok"),),
        ),
        Probe(
            "codex",
            "2026-12-18T10:00:03Z",
            2.1,
            (Check("egress.relay", passed=False, detail="dead"),),
        ),
    ]
    wv_isolation_probe.write_result(tmp_path, "abc123", probes)
    record = json.loads((tmp_path / wv_isolation_probe.RESULT_NAME).read_text(encoding="utf-8"))
    verify_equal(record["protocol_sha256"], "abc123")
    verify(record["utc"].endswith("Z") and not record["passed"])
    verify_equal([p["harness"] for p in record["probes"]], ["claude", "codex"])
    codex = record["probes"][1]
    verify_equal(codex["checks"][0], {"name": "egress.relay", "passed": False, "detail": "dead"})
    verify_equal(record["probes"][0]["utc"], "2026-12-18T10:00:00Z")


def test_the_plan_groups_arms_by_harness_once() -> None:
    slots = [Slot("codex", "base", "f", "t", 1), Slot("claude", "toolkit", "f", "t", 1),
             Slot("claude", "base", "f", "t", 2), Slot("claude", "base", "f", "t", 1)]  # fmt: skip
    verify_equal(
        wv_isolation_probe.by_harness(slots),
        {"claude": ["base", "toolkit"], "codex": ["base"]},
    )


def test_check_start_probes_each_harness_once_and_lists_every_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []

    def probe(harness: str, _arms: list[str], _assets: Json, _out: Path) -> Probe:
        seen.append(harness)
        bad = (
            Check("egress.relay", passed=False, detail="dead"),
            Check("answer_key.a", passed=False, detail="open"),
        )
        return Probe(
            harness, "t", 0.1, bad if harness == "codex" else (Check("x", passed=True, detail=""),)
        )

    monkeypatch.setattr(wv_isolation_probe, "probe_harness", probe)
    slots = [Slot("claude", "base", "f", "t", 1), Slot("codex", "base", "f", "t", 1)]
    lines = wv_isolation_probe.check_start(tmp_path, _assets(), slots, "h")
    verify_equal(seen, ["claude", "codex"])
    verify_equal(len(lines), 2)
    verify("check egress.relay: dead" in lines[0] and "check answer_key.a: open" in lines[1])
    verify((tmp_path / wv_isolation_probe.RESULT_NAME).is_file())


def test_check_start_reports_an_unwritable_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ok = Probe("claude", "t", 0.1, (Check("x", passed=True, detail=""),))
    monkeypatch.setattr(wv_isolation_probe, "probe_harness", lambda *_a: ok)

    def refuse(*_a: Json) -> None:
        msg = "disk full"
        raise OSError(msg)

    monkeypatch.setattr(wv_isolation_probe, "write_result", refuse)
    lines = wv_isolation_probe.check_start(
        tmp_path, _assets(), [Slot("claude", "base", "f", "t", 1)], "h"
    )
    verify(len(lines) == 1 and "disk full" in lines[0])


# ------------------------------------------------------------ the start of a run


def _main(
    run_env: Json, monkeypatch: pytest.MonkeyPatch, errors: list[str]
) -> tuple[int, list[tuple[Json, ...]]]:
    protocol = support.write_protocol(run_env)
    support.patch_start(monkeypatch)
    calls: list[tuple[Json, ...]] = []

    def check(*args: Json) -> list[str]:
        calls.append(args)
        return errors

    monkeypatch.setattr(wv_run, "check_isolation", check)
    monkeypatch.setattr(wv_run, "run_attempt", lambda *_a: pytest.fail("an attempt started"))
    if not errors:
        monkeypatch.setattr(wv_run, "run_attempt", lambda *_a: support.SCORED)
    return wv_run.main(support.run_argv(run_env, protocol)), calls


def test_main_exits_2_and_starts_no_attempt_when_the_probe_fails(
    run_env: Json, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, calls = _main(
        run_env,
        monkeypatch,
        ["isolation probe failed for harness claude, check egress.relay: dead"],
    )
    verify_equal(code, 2)
    verify_equal(len(calls), 1)
    verify_equal(
        capsys.readouterr().err.splitlines(),
        ["error: isolation probe failed for harness claude, check egress.relay: dead"],
    )


SHA256_HEX_LENGTH = 64


def test_main_runs_the_probe_once_with_the_out_folder_and_the_protocol_hash(
    run_env: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, calls = _main(run_env, monkeypatch, [])
    verify_equal(code, 0)
    verify_equal(len(calls), 1)
    out, _, slots, sha = calls[0]
    verify_equal(out, run_env["out"].resolve())
    if not isinstance(slots, list):
        pytest.fail(f"slots is not a list: {type(slots).__name__}")
    verify_equal([s.harness for s in slots], ["claude"])
    verify(isinstance(sha, str) and len(sha) == SHA256_HEX_LENGTH)


def test_a_dry_run_starts_no_probe(run_env: Json, monkeypatch: pytest.MonkeyPatch) -> None:
    protocol = support.write_protocol(run_env)
    support.patch_start(monkeypatch)
    monkeypatch.setattr(wv_run, "check_isolation", lambda *_a: pytest.fail("the probe ran"))
    verify_equal(wv_run.main([*support.run_argv(run_env, protocol), "--dry-run"]), 0)


def test_a_failed_start_check_runs_no_probe(run_env: Json, monkeypatch: pytest.MonkeyPatch) -> None:
    protocol = support.write_protocol(run_env)
    support.patch_start(monkeypatch)
    monkeypatch.setattr(wv_attempts, "start_errors", lambda *_a: ["bad start"])
    monkeypatch.setattr(wv_run, "check_isolation", lambda *_a: pytest.fail("the probe ran"))
    verify_equal(wv_run.main(support.run_argv(run_env, protocol)), 2)


def test_the_probe_program_names_every_check_it_runs() -> None:
    spec = {"answer_key": {"a": ["x"], "b": ["y"]}}
    names = wv_isolation_probe_script.expected_names(spec)
    verify_equal(len(names), len(set(names)))
    verify({"egress.relay", "records.forge_call", "answer_key.a", "answer_key.b"} <= set(names))


def test_the_forge_call_fails_when_gh_is_not_on_the_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    results: wv_isolation_probe_script.Results = {}
    wv_isolation_probe_script.forge_call(results)
    outcome = results[wv_isolation_probe_script.FORGE_CALL]
    verify(not outcome["passed"] and "not on PATH" in outcome["detail"], str(outcome))
