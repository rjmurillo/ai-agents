"""Contract tests for the github-url-intercept fold into github.

The `github-url-intercept` skill folded into `github` (ADR-131 Amendment
2026-12-08). Its procedure lives in `references/url-intercept.md`, its URL
examples in `references/url-patterns.md`, and its scripts in `scripts/url/`.
These tests pin what a later edit can break without another gate noticing:
the URL trigger in the `github` description, the moved files in every
rendered tree, the body pointers, and the retired skill trees.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.require_support import require
from tests.skills.fold_contract_support import frontmatter_description, read_text

# Any value a test checks.
_Value = Any


def _verify(condition: _Value, message: str = "requirement failed") -> None:
    """Fail the test with message unless condition is truthy.

    Args:
        condition: The value that must be truthy.
        message: The failure text.
    """
    require(condition, message)


_ROOT = Path(__file__).resolve().parents[3]
_DESCRIPTION_CAP = 200
_TEMPLATE = _ROOT / "templates" / "skills" / "github.SKILL.md.tmpl"
_RETIRED = "github-url-intercept"
_RENDERED_ROOTS = [
    _ROOT / ".claude" / "skills",
    _ROOT / "src" / "claude" / "skills",
    _ROOT / "src" / "codex" / "skills",
    _ROOT / "src" / "copilot-cli" / "skills",
    _ROOT / "src" / "cursor" / "skills",
    _ROOT / "src" / "muse" / "skills",
    _ROOT / "src" / "hermes" / "project-toolkit-delivery" / "skills",
]
_RETIRED_ROOTS = [*_RENDERED_ROOTS, _ROOT / ".agents" / "skills"]
_MOVED_FILES = (
    "references/url-intercept.md",
    "references/url-patterns.md",
    "scripts/url/test_url_routing.py",
    "scripts/url/gist_routing.py",
    "scripts/url/url_validation.py",
)


def test_description_carries_the_url_trigger() -> None:
    description = frontmatter_description(read_text(_TEMPLATE))
    for phrase in ("github.com", "gist", '"analyze this PR"', "never fetch HTML"):
        _verify(phrase in description, f"github description lost {phrase!r}: {description!r}")
    _verify(_RETIRED not in description, "github description still names the retired skill")
    _verify(
        len(description) <= _DESCRIPTION_CAP,
        f"description is {len(description)} chars, cap {_DESCRIPTION_CAP}",
    )


@pytest.mark.parametrize("root", _RENDERED_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("relative", _MOVED_FILES)
def test_moved_files_ship_in_every_tree(root: Path, relative: str) -> None:
    path = root / "github" / relative
    _verify(path.is_file(), f"missing {path.relative_to(_ROOT)}")


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
def test_retired_skill_tree_is_absent(root: Path) -> None:
    path = root / _RETIRED
    _verify(not path.exists() and not path.is_symlink(), f"{path.relative_to(_ROOT)} still exists")


def test_template_is_absent() -> None:
    path = _ROOT / "templates" / "skills" / f"{_RETIRED}.SKILL.md.tmpl"
    _verify(not path.exists(), f"{path.relative_to(_ROOT)} still exists")


def test_body_routes_urls_to_the_reference_not_the_validator() -> None:
    body = read_text(_TEMPLATE)
    line = next((ln for ln in body.splitlines() if ln.startswith("github.com or gist URL")), "")
    _verify("references/url-intercept.md" in line, f"Decision Tree URL line missing: {line!r}")
    _verify("test_url_routing.py" not in line, "Decision Tree sends URLs to the validator first")
    _verify("[url-intercept.md](references/url-intercept.md)" in body, "See Also row missing")


def test_reference_runs_the_moved_script_path() -> None:
    reference = read_text(
        _ROOT / "src" / "claude" / "skills" / "github" / "references" / "url-intercept.md"
    )
    _verify(
        "skills/github/scripts/url/test_url_routing.py" in reference, "script path not repointed"
    )
    _verify(f"skills/{_RETIRED}/" not in reference, "reference still runs the retired path")
