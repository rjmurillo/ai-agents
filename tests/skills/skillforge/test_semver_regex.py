"""Tests for the SkillForge SemVer pattern.

The pattern follows SemVer 2.0.0. Before this, it accepted ``01.0.0`` and
rejected the valid ``1.0.0-rc-hotfix``. ``validate-skill.py`` imports the
pattern, so a test also checks that no second copy comes back.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

_SCRIPT_DIR = Path(__file__).resolve().parents[3] / ".claude" / "skills" / "skillforge" / "scripts"
_SAVED_SYS_PATH = list(sys.path)
sys.path.insert(0, str(_SCRIPT_DIR))
from _constants import SEMVER_REGEX

sys.path[:] = _SAVED_SYS_PATH


@pytest.mark.parametrize(
    "version",
    [
        "0.0.0",
        "1.0.0",
        "10.20.30",
        "1.0.0-rc-hotfix",
        "1.0.0-beta.1",
        "1.0.0-0.3.7",
        "1.0.0-x-y-z.--",
        "1.0.0+build.5",
        "1.0.0+001",
        "2.0.0-alpha.1+sha.5114f85",
    ],
)
def test_valid_semver_matches(version: str) -> None:
    assert re.match(SEMVER_REGEX, version)


@pytest.mark.parametrize(
    "version",
    [
        "01.0.0",
        "1.01.0",
        "1.0.01",
        "1.0",
        "1.0.0.0",
        "v1.0.0",
        "1.0.0-",
        "1.0.0-01",
        "1.0.0-beta..1",
        "1.0.0+",
        "1.0.0+build..5",
        "1.0.0\n",
        "1.٠.0",
        "",
    ],
)
def test_invalid_semver_is_rejected(version: str) -> None:
    assert not re.match(SEMVER_REGEX, version)


def test_validator_holds_no_second_copy_of_the_pattern() -> None:
    source = (_SCRIPT_DIR / "validate-skill.py").read_text(encoding="utf-8")
    assert "SEMVER_REGEX =" not in source
    assert "        SEMVER_REGEX,\n" in source
