"""The ship preflight reads axis names with the marker validator's character class.

``_PASS_AXES_RE`` in ``ship_preflight.py`` copies the axis grammar of
``_MARKER_VALUE_RE`` in the review skill's ``validate_review_marker.py``. These
tests load the real validator, so they fail when one side changes alone.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

from tests.require_support import require_equal as verify_equal

REPO = Path(__file__).resolve().parents[3]
VALIDATOR = REPO / "src" / "claude" / "skills" / "review" / "scripts" / "validate_review_marker.py"
SHA = "a" * 40
CHARACTER_CLASS = re.compile(r"\[[^\]]+\]")


@pytest.fixture(scope="module")
def marker_value_re() -> re.Pattern[str]:
    """Load the real validator module.

    Returns:
        Its ``_MARKER_VALUE_RE``, the canonical marker pattern.
    """
    name = "validate_review_marker_canonical"
    spec = importlib.util.spec_from_file_location(name, VALIDATOR)
    if spec is None or spec.loader is None:
        pytest.fail(f"cannot load the marker validator at {VALIDATOR}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        del sys.modules[name]
    return vars(module)["_MARKER_VALUE_RE"]


def test_pass_axes_grammar_matches_the_marker_validator(scripts, marker_value_re):
    """The preflight character class is the validator's class plus the list comma."""
    canonical = CHARACTER_CLASS.search(marker_value_re.pattern).group(0)
    copy = CHARACTER_CLASS.search(vars(scripts[2])["_PASS_AXES_RE"].pattern).group(0)
    verify_equal(copy.replace(",", ""), canonical)


@pytest.mark.parametrize("axes", ["analyst", "code_quality,QA", "a-b,c_d,E9"])
def test_preflight_reads_every_axis_list_the_validator_accepts(scripts, marker_value_re, axes):
    """A list the real validator accepts comes back whole from the preflight pattern."""
    value = f"/review@{axes} on {SHA}"
    verify_equal(marker_value_re.fullmatch(value).group("axes"), axes)
    verify_equal(vars(scripts[2])["_PASS_AXES_RE"].search(value).group(1), axes)
