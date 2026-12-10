"""The ship spec names every STOP reason, NEXT act, and push lock cause the scripts can print.

#7586 builds the driver's STOP table from this set, so a reason the spec
omits would leave a STOP with no fix section.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

ROOT = Path(__file__).resolve().parents[3]
SPEC = ROOT / ".project-toolkit" / "specs" / "SPEC-ship-driver.md"
PAGE = ROOT / "docs" / "skills" / "ship.md"
SCRIPTS = ROOT / "src" / "claude" / "skills" / "ship" / "scripts"
_TOKEN = r'"([a-z][a-z0-9-]*)"'


def next_acts() -> set[str]:
    """Every literal act passed to ``result.next`` in the ship scripts."""
    acts: set[str] = set()
    for path in sorted(SCRIPTS.glob("*.py")):  # _ship_pr_create.py ends the publish run too
        for line in path.read_text(encoding="utf-8").splitlines():
            if ".next(" in line:
                acts.update(re.findall(_TOKEN, line))
    return acts


def missing_from(spec: str, names: set[str]) -> list[str]:
    return sorted(name for name in names if f"`{name}`" not in spec)


@pytest.mark.parametrize("index", [1, 2, 3])
def test_every_stop_reason_is_in_the_spec(scripts, index):
    assert missing_from(SPEC.read_text(encoding="utf-8"), set(scripts[index].REASONS)) == []


def test_every_next_act_is_in_the_spec():
    acts = next_acts()
    assert {"preflight", "rerun-pipeline", "compare-paths-by-hand", "discharge"} <= acts
    assert missing_from(SPEC.read_text(encoding="utf-8"), acts) == []


def test_a_name_the_spec_omits_is_reported():
    spec = SPEC.read_text(encoding="utf-8").replace("`paths-not-checked`", "paths-not-checked")
    assert missing_from(spec, {"paths-not-checked", "tree-dirty"}) == ["paths-not-checked"]


def push_lock_causes() -> set[str]:
    """Read the causes from the push lock source.

    Returns:
        Every cause literal the lock can report.
    """
    source = (SCRIPTS / "_ship_push_lock.py").read_text(encoding="utf-8")
    return set(re.findall(r'cause = "([a-z][a-z-]*)"', source))


@pytest.mark.parametrize(
    "document", ["spec", "page", "docstring"], ids=["spec", "reference-page", "lock-docstring"]
)
def test_every_push_lock_cause_is_documented(scripts, document):
    causes = push_lock_causes()
    verify({"no-flock", "no-home", "mkdir-failed", "open-failed", "flock-failed"} <= causes)
    texts = {
        "spec": SPEC.read_text(encoding="utf-8"),
        "page": PAGE.read_text(encoding="utf-8"),
        "docstring": scripts[0].push_lock.__doc__,
    }
    verify_equal(missing_from(texts[document], causes), [])


@pytest.mark.parametrize("document", [SPEC, PAGE], ids=["spec", "reference-page"])
def test_the_cause_key_is_documented(document):
    verify("PUSH_LOCK_CAUSE" in document.read_text(encoding="utf-8"))


def test_a_cause_the_documents_omit_is_reported():
    verify_equal(missing_from("only `no-flock` is named", {"no-flock", "no-home"}), ["no-home"])
