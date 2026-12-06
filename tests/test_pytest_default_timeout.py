"""Regression coverage for the default pytest-timeout guard (issue #4184)."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import tomllib

REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPO_ROOT / "pyproject.toml"


def test_pytest_addopts_declares_default_per_test_timeout() -> None:
    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))

    addopts = data["tool"]["pytest"]["ini_options"]["addopts"].split()

    assert "--timeout=120" in addopts


# Clock kept: a real child pytest must stop a hanging test at its 1 s timeout, so the wall time
# of that child is the behavior. No count or injected clock sees it: the work runs in another
# process, outside the interpreter that a step meter watches. Measured 2026-12-06: 1.4762 to
# 1.4895 s over 5 runs, no two readings equal. The real bound is timeout=30 on subprocess.run,
# which raises TimeoutExpired first, so the elapsed assert below is a second report of that bound
# and cannot fail alone. The headroom is 20 times. A loaded runner can fail this with correct code.
def test_pytest_timeout_terminates_hanging_test_module(tmp_path: Path) -> None:
    hanging_test = tmp_path / "test_hangs.py"
    hanging_test.write_text(
        "import time\n\ndef test_hangs_longer_than_timeout():\n    time.sleep(60)\n",
        encoding="utf-8",
    )

    started = time.monotonic()
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(hanging_test),
            "--rootdir",
            str(REPO_ROOT),
            "--timeout=1",
            "-q",
            "--tb=short",
            "--disable-warnings",
        ],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    elapsed = time.monotonic() - started
    output = result.stdout + result.stderr

    assert result.returncode != 0
    assert elapsed < 30, f"the child pytest ran for {elapsed:.1f}s, bound 30s"
    assert "Timeout" in output
