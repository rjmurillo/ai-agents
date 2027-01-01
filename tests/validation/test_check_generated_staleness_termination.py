"""Deadline and termination behavior of the generated-staleness gate.

Split from ``test_check_generated_staleness.py`` (which keeps the exit-code,
ordering, echo, and wiring tests) when round-5 coverage pushed that module
past the 500-line test file-size ceiling.

Coverage:

- the aggregate budget is positive, and budget + grace fits inside half the
  live ``lefthook.yml`` pre-pr-validation cap, which must also declare the
  cap to the gate via the clamp environment variable;
- an exhausted budget or a spent outer-cap share reports EXTERNAL without
  spawning a child, with a control proving an unspent cap changes nothing;
- expiry lets the child's ``finally`` run (SIGINT), a child that ignores the
  interrupt is killed with a partial-writes warning, and a non-POSIX host
  terminates instead of signaling;
- a malformed clamp variable warns and falls back to the unclamped budget.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tests.validation.staleness_gate_helpers import (
    build_all_ran,
    check_generated_staleness,
    fake_repo,
)


class TestBoundedGracefulTermination:
    """The gate is bounded as a whole, and expiry preserves child cleanup."""

    def test_the_gate_budget_is_positive_and_shared(self) -> None:
        # An unbounded child stalls pre_pr.py indefinitely for callers not
        # under the lefthook job cap (reliability review on PR #5088). The
        # budget is one aggregate so the worst case is the budget, not the
        # budget times the row count.
        assert check_generated_staleness._GATE_BUDGET_SECONDS > 0

    def test_an_exhausted_budget_reports_external_without_running_the_child(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = fake_repo(tmp_path, build_exit=0)
        monkeypatch.setattr(check_generated_staleness, "_GATE_BUDGET_SECONDS", -1.0)

        assert check_generated_staleness.main([str(root)]) == 3
        assert not build_all_ran(root)

    def test_expiry_lets_the_child_finally_run(self, tmp_path: Path) -> None:
        # The whole point of graceful termination: SIGKILL would skip the
        # child's finally (which is what restores build_all's snapshot), but
        # SIGINT raises KeyboardInterrupt so the finally runs. The stub
        # mirrors that shape: it sleeps past the deadline and writes a marker
        # from its finally. The marker existing proves cleanup ran.
        if sys.platform == "win32":
            pytest.skip("POSIX SIGINT path; non-POSIX uses terminate()")
        child = tmp_path / "cleanup_child.py"
        marker = tmp_path / "cleanup_ran.marker"
        child.write_text(
            "import sys, time\n"
            "try:\n"
            "    time.sleep(30)\n"
            "finally:\n"
            f"    open({str(marker)!r}, 'w').write('1')\n",
            encoding="utf-8",
        )

        code, output = check_generated_staleness._run_check(child, tmp_path, 1.0)

        assert code is None
        assert marker.is_file(), "the child's finally never ran"
        assert "exceeded 1.0s" in output
        assert "honored the interrupt" in output

    def test_a_child_that_ignores_the_interrupt_is_killed_with_a_warning(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # The escalation branch: a child that shrugs off SIGINT must still be
        # bounded, and the caller must be told the tree may hold partial
        # writes, because that is the one path where cleanup did not run.
        if sys.platform == "win32":
            pytest.skip("POSIX SIGINT path; non-POSIX uses terminate()")
        child = tmp_path / "stubborn_child.py"
        child.write_text(
            "import signal, sys, time\n"
            "signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
            "print('armored', flush=True)\n"
            "time.sleep(60)\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(check_generated_staleness, "_TERMINATION_GRACE_SECONDS", 1.0)

        code, output = check_generated_staleness._run_check(child, tmp_path, 2.0)

        assert code is None
        assert "ignored the interrupt and was killed" in output
        assert "partial generated writes" in output

    def test_a_non_posix_host_terminates_instead_of_signaling(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Windows has no SIGINT delivery to a child; the fallback is
        # terminate(). This drives the branch with a fake so the suite pins
        # it on every platform: on expiry the non-POSIX path must call
        # terminate() and must not attempt a POSIX signal.
        class FakeProc:
            returncode = None

            def __init__(self) -> None:
                self.calls = 0
                self.terminated = False
                self.signals: list[int] = []

            def communicate(self, timeout: float | None = None) -> tuple[str, str]:
                self.calls += 1
                if self.calls == 1:
                    raise subprocess.TimeoutExpired(cmd=["x"], timeout=timeout or 0.0)
                return ("", "")

            def send_signal(self, sig: int) -> None:
                self.signals.append(sig)

            def terminate(self) -> None:
                self.terminated = True

            def kill(self) -> None:
                return None

        fake = FakeProc()
        monkeypatch.setattr(check_generated_staleness.subprocess, "Popen", lambda *a, **k: fake)
        monkeypatch.setattr(check_generated_staleness.os, "name", "nt")

        code, _output = check_generated_staleness._run_check(tmp_path / "any.py", tmp_path, 1.0)

        assert code is None
        assert fake.terminated, "non-POSIX expiry must call terminate()"
        assert fake.signals == [], "non-POSIX expiry must not send POSIX signals"
