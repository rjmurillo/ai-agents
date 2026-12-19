"""Tests that each test module with a real-jail test says that CI skips it.

`.github/workflows/pytest.yml` installs no bubblewrap, so a test that needs a real `bwrap`
jail skips in CI. The module docstring must say so, and the workflow must still hold no
bubblewrap install (when it gains one, the docstring lines and the README line change).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.require_support import require as verify

HERE = Path(__file__).parent
REPO = HERE.parent.parent
NOTE = "CI skips the real-jail test"
MODULES = sorted(
    p
    for p in HERE.glob("test_workflow_value_*.py")
    if p != Path(__file__)
    and (
        "bubblewrap cannot start" in p.read_text(encoding="utf-8")
        or "NEEDS_BWRAP" in p.read_text(encoding="utf-8")
        or "REAL_BWRAP" in p.read_text(encoding="utf-8")
    )
)


MIN_MODULES = 7


def test_the_real_jail_test_modules_are_found() -> None:
    verify(len(MODULES) >= MIN_MODULES, str([p.name for p in MODULES]))


@pytest.mark.parametrize("module", MODULES, ids=lambda p: p.name)
def test_a_real_jail_test_module_says_that_ci_skips_it(module: Path) -> None:
    doc = module.read_text(encoding="utf-8").split('"""')[1]
    verify(NOTE in doc, f"{module.name} docstring lacks: {NOTE}")


def test_the_pytest_workflow_installs_no_bubblewrap() -> None:
    text = (REPO / ".github" / "workflows" / "pytest.yml").read_text(encoding="utf-8").lower()
    verify("bubblewrap" not in text and "bwrap" not in text, "the workflow now installs bwrap")
