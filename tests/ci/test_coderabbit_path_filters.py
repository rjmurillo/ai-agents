"""CodeRabbit skips generated ``SKILL.md`` copies and still reviews their sources.

Issue #7854. ``build_all.py`` renders each ``templates/skills/<name>.SKILL.md.tmpl``
to one copy per plugin tree. A bot finding on a copy must be fixed in the
template, so ``.coderabbit.config.ts`` excludes the copies from review.

CodeRabbit matches ``path_filters`` with Minimatch, where ``*`` stays inside one
path segment. ``PurePosixPath.full_match`` has the same segment rule;
``fnmatch`` does not, and would hide a glob that is too broad. CodeRabbit ignores
case, so the matcher here does too.
Source: https://docs.coderabbit.ai/pr-reviews/which-files
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path, PurePosixPath

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG = REPO_ROOT / ".coderabbit.config.ts"
BOT_DOC = REPO_ROOT / ".project-toolkit" / "devops" / "BOT-CONFIGURATION.md"
TEMPLATE_DIR = "templates/skills"
TEMPLATE_SUFFIX = ".SKILL.md.tmpl"

_PATH_FILTERS_RE = re.compile(r"path_filters:\s*\[(?P<body>.*?)\]", re.DOTALL)
_COMMENT_RE = re.compile(r"^\s*//.*$", re.MULTILINE)
_STRING_RE = re.compile(r'"([^"]+)"')


def _path_filters(source: Path) -> list[str]:
    match = _PATH_FILTERS_RE.search(source.read_text(encoding="utf-8"))
    assert match is not None, f"{source.name} has no path_filters array"
    return _STRING_RE.findall(_COMMENT_RE.sub("", match["body"]))


def _matches(path: str, glob: str) -> bool:
    return PurePosixPath(path).full_match(glob, case_sensitive=False)


def _is_reviewed(path: str, filters: list[str]) -> bool:
    """Apply CodeRabbit's rule: match an include if any exist, and no exclude."""
    excludes = [item[1:] for item in filters if item.startswith("!")]
    includes = [item for item in filters if not item.startswith("!")]
    if any(_matches(path, glob) for glob in excludes):
        return False
    return not includes or any(_matches(path, glob) for glob in includes)


def _tracked_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=60,
    )
    return [path for path in result.stdout.split("\0") if path]


@pytest.fixture(scope="module")
def filters() -> list[str]:
    return _path_filters(CONFIG)


@pytest.fixture(scope="module")
def tracked() -> list[str]:
    return _tracked_files()


@pytest.fixture(scope="module")
def template_names(tracked: list[str]) -> set[str]:
    names = {
        PurePosixPath(path).name.removesuffix(TEMPLATE_SUFFIX)
        for path in tracked
        if path.startswith(f"{TEMPLATE_DIR}/") and path.endswith(TEMPLATE_SUFFIX)
    }
    assert names, "no skill templates found; the checks below would be vacuous"
    return names


def _is_generated_copy(path: str, template_names: set[str]) -> bool:
    parts = PurePosixPath(path).parts
    return (
        len(parts) >= 4
        and parts[0] in {"src", ".claude"}
        and parts[-3] == "skills"
        and parts[-1] == "SKILL.md"
        and parts[-2] in template_names
    )


def test_no_generated_copy_is_reviewed(
    filters: list[str], tracked: list[str], template_names: set[str]
) -> None:
    copies = [path for path in tracked if _is_generated_copy(path, template_names)]
    assert copies, "no generated copies found; the check is vacuous"

    reviewed = [path for path in copies if _is_reviewed(path, filters)]

    assert not reviewed, (
        f"{len(reviewed)} of {len(copies)} generated SKILL.md copies are still reviewed; "
        f"exclude them in {CONFIG.name}: {reviewed[:5]}"
    )


def test_every_excluded_skill_file_is_a_generated_copy(
    filters: list[str], tracked: list[str], template_names: set[str]
) -> None:
    """A filter that hides a hand-edited skill file removes the only review it gets."""
    hidden_sources = [
        path
        for path in tracked
        if "/skills/" in path
        and path.startswith(("src/", ".claude/", "templates/"))
        and not _is_reviewed(path, filters)
        and not _is_generated_copy(path, template_names)
    ]

    assert not hidden_sources, f"filters hide non-generated files: {hidden_sources[:5]}"


def test_templates_and_references_stay_reviewed(filters: list[str], tracked: list[str]) -> None:
    sources = [
        path
        for path in tracked
        if path.startswith(f"{TEMPLATE_DIR}/")
        or (path.startswith("src/claude/skills/") and "/references/" in path)
    ]
    assert any(path.startswith(f"{TEMPLATE_DIR}/") for path in sources)
    assert any("/references/" in path for path in sources)

    assert [path for path in sources if not _is_reviewed(path, filters)] == []


def test_filters_hold_exclusions_only(filters: list[str]) -> None:
    """One include pattern turns the list into an allowlist and stops other reviews."""
    assert filters
    assert [item for item in filters if not item.startswith("!")] == []


def test_bot_configuration_doc_lists_the_same_filters(filters: list[str]) -> None:
    assert _path_filters(BOT_DOC) == filters


@pytest.mark.parametrize(
    ("path", "filters", "expected"),
    [
        ("src/claude/skills/memory/SKILL.md", ["!src/*/skills/*/SKILL.md"], False),
        ("src/claude/skills/memory/references/gate.md", ["!src/*/skills/*/SKILL.md"], True),
        ("src/hermes/pack/skills/memory/SKILL.md", ["!src/*/skills/*/SKILL.md"], True),
        ("src/claude/skills/memory/references/gate.md", ["!src/*/skills/**"], False),
        ("src/claude/skills/memory/Bin/tool.py", ["!**/bin/**"], False),
        ("docs/a.md", ["src/**"], False),
        ("src/a.py", ["src/**", "!src/a.py"], False),
        ("docs/a.md", [], True),
    ],
)
def test_matcher_follows_coderabbit_semantics(
    path: str, filters: list[str], expected: bool
) -> None:
    assert _is_reviewed(path, filters) is expected


def test_reader_ignores_commented_out_filters(tmp_path: Path) -> None:
    config = tmp_path / "config.ts"
    config.write_text(
        'path_filters: [\n  // "!commented/**",\n  "!kept/**",\n],\n', encoding="utf-8"
    )

    assert _path_filters(config) == ["!kept/**"]


def test_reader_fails_when_the_array_is_missing(tmp_path: Path) -> None:
    config = tmp_path / "config.ts"
    config.write_text("reviews: {}\n", encoding="utf-8")

    with pytest.raises(AssertionError, match="no path_filters array"):
        _path_filters(config)
