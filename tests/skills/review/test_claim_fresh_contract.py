"""The skill text, its resources, and the docs page state the claim rule alike.

``SKILL.md`` names ``claim_fresh_invocation.py`` and says to escalate when the
claim does not exit 0. ``resources/round-cap.md`` lists every exit code, the
frozen-finding contract and the docs page repeat the rule, and the script's
``--help`` prints the exit codes.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from claim_fresh_helpers import (
    PROJECT_ROOT,
    SKILL_DIR,
    expect,
    expect_in,
    expect_not_in,
    load_script,
)

OLD_RULE = "that fresh invocation also ends its round 5"

mod = load_script()


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_rendered_skill_routes_round_five_through_the_claim() -> None:
    text = _read(SKILL_DIR / "SKILL.md")
    expect_in("`claim_fresh_invocation.py claim`: exit 0 starts the one fresh invocation", text)
    expect_in("or the claim does not exit 0", text)
    expect_in("| `claim_fresh_invocation.py` (same directory) |", text)
    expect_not_in(OLD_RULE, text)


def test_round_cap_resource_lists_every_exit_code() -> None:
    text = _read(SKILL_DIR / "resources" / "round-cap.md")
    for code in ("`0`", "`1`", "`2`", "`3`"):
        expect_in(f"| {code} |", text)
    expect_not_in("in-invocation tracking, no PR-comment marker", text)
    expect_in("Only a human checkpoint runs `reset`", text)
    expect_in("Never invent a key", text)
    expect_in("a brief that may change branch names a `--key` at its start", text)


def test_contract_and_docs_page_escalate_on_any_nonzero_claim() -> None:
    contract = _read(SKILL_DIR / "resources" / "frozen-finding-contract.md")
    page = _read(PROJECT_ROOT / "docs" / "skills" / "review.md")
    for text in (contract, page):
        expect_in("or the claim does not exit 0", text)
        expect_not_in(OLD_RULE, text)
    expect_in("| `claim_fresh_invocation.py` |", page)


def test_no_text_names_the_replaced_ref_design() -> None:
    for path in (
        SKILL_DIR / "resources" / "round-cap.md",
        PROJECT_ROOT / "docs" / "skills" / "review.md",
        SKILL_DIR / "scripts" / "claim_fresh_invocation.py",
    ):
        expect_not_in("refs/review-fresh", _read(path))


def test_help_prints_the_exit_codes(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        mod.main(["--help"])
    expect(excinfo.value.code, mod.EXIT_OK)
    out = capsys.readouterr().out
    expect_in("EXIT CODES", out)
    expect_in("3 - External error", out)
