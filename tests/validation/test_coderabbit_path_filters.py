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
from pathlib import Path, PurePosixPath

import pytest

from scripts.validation.check_doc_interpreter_portability import tracked_files
from tests.lib.expectations import expect, expect_equal

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG = REPO_ROOT / ".coderabbit.config.ts"
BOT_DOC = REPO_ROOT / ".project-toolkit" / "devops" / "BOT-CONFIGURATION.md"
TEMPLATE_PREFIX = "templates/skills/"
TEMPLATE_SUFFIX = ".SKILL.md.tmpl"

_PATH_FILTERS_RE = re.compile(r"path_filters:\s*\[(?P<body>.*?)\]", re.DOTALL)
_COMMENT_RE = re.compile(r"^\s*//.*$", re.MULTILINE)
_STRING_RE = re.compile(r'"([^"]+)"')
_COPY_RE = re.compile(r"^(?:src|\.claude)/(?:[^/]+/)*skills/(?P<name>[^/]+)/SKILL\.md$")


def _path_filters(source: Path) -> list[str]:
    match = _PATH_FILTERS_RE.search(source.read_text(encoding="utf-8"))
    if match is None:
        pytest.fail(f"{source.name} has no path_filters array")
    return _STRING_RE.findall(_COMMENT_RE.sub("", match["body"]))


def _matches_any(path: str, globs: list[str]) -> bool:
    candidate = PurePosixPath(path)
    return any(candidate.full_match(glob, case_sensitive=False) for glob in globs)


# CodeRabbit's rule: a file must match an include if any exist, and no exclude.
def _is_reviewed(path: str, filters: list[str]) -> bool:
    includes = [item for item in filters if not item.startswith("!")]
    excludes = [item.removeprefix("!") for item in filters if item.startswith("!")]
    included = not includes or _matches_any(path, includes)
    return included and not _matches_any(path, excludes)


@pytest.fixture(scope="module")
def filters() -> list[str]:
    return _path_filters(CONFIG)


@pytest.fixture(scope="module")
def tracked() -> list[str]:
    return tracked_files(REPO_ROOT)


@pytest.fixture(scope="module")
def copies(tracked: list[str]) -> set[str]:
    names = {
        path.removeprefix(TEMPLATE_PREFIX).removesuffix(TEMPLATE_SUFFIX)
        for path in tracked
        if path.startswith(TEMPLATE_PREFIX) and path.endswith(TEMPLATE_SUFFIX)
    }
    found = {path for path in tracked if (m := _COPY_RE.match(path)) and m["name"] in names}
    expect(found, "no generated SKILL.md copies found, so these checks prove nothing")
    return found


def test_no_generated_copy_is_reviewed(filters: list[str], copies: set[str]) -> None:
    reviewed = sorted(path for path in copies if _is_reviewed(path, filters))
    expect(
        not reviewed,
        f"{len(reviewed)} of {len(copies)} generated SKILL.md copies are still reviewed; "
        f"exclude them in {CONFIG.name}: {reviewed[:5]}",
    )


def test_every_hidden_skill_file_is_a_generated_copy(
    filters: list[str], tracked: list[str], copies: set[str]
) -> None:
    """A filter that hides a hand-edited skill file removes its CodeRabbit review."""
    skill_files = {
        path
        for path in tracked
        if "/skills/" in path and path.startswith(("src/", ".claude/", TEMPLATE_PREFIX))
    }
    hidden = {path for path in skill_files if not _is_reviewed(path, filters)}
    expect_equal(sorted(hidden - copies), [])


@pytest.mark.parametrize("fragment", [TEMPLATE_PREFIX, "/references/"])
def test_skill_sources_stay_reviewed(fragment: str, filters: list[str], tracked: list[str]) -> None:
    sources = [
        path
        for path in tracked
        if fragment in path and path.startswith((TEMPLATE_PREFIX, "src/claude/skills/"))
    ]
    expect(sources, f"no tracked skill source contains {fragment}")
    expect_equal([path for path in sources if not _is_reviewed(path, filters)], [])


def test_filters_hold_exclusions_only(filters: list[str]) -> None:
    """One include pattern turns the list into an allowlist and stops other reviews."""
    expect(filters, "path_filters is empty")
    expect_equal([item for item in filters if not item.startswith("!")], [])


def test_bot_configuration_doc_lists_the_same_filters(filters: list[str]) -> None:
    expect_equal(_path_filters(BOT_DOC), filters)


@pytest.mark.parametrize(
    ("path", "globs"),
    [
        ("src/claude/skills/memory/SKILL.md", ["!src/*/skills/*/SKILL.md"]),
        ("src/claude/skills/memory/references/gate.md", ["!src/*/skills/**"]),
        ("src/claude/skills/memory/Bin/tool.py", ["!**/bin/**"]),
        ("docs/a.md", ["src/**"]),
        ("src/a.py", ["src/**", "!src/a.py"]),
    ],
)
def test_matcher_skips(path: str, globs: list[str]) -> None:
    expect(not _is_reviewed(path, globs), f"{path} must be skipped by {globs}")


@pytest.mark.parametrize(
    ("path", "globs"),
    [
        ("src/claude/skills/memory/references/gate.md", ["!src/*/skills/*/SKILL.md"]),
        ("src/hermes/pack/skills/memory/SKILL.md", ["!src/*/skills/*/SKILL.md"]),
        ("src/a.py", ["src/**"]),
        ("docs/a.md", []),
    ],
)
def test_matcher_reviews(path: str, globs: list[str]) -> None:
    expect(_is_reviewed(path, globs), f"{path} must be reviewed under {globs}")


def test_reader_ignores_commented_out_filters(tmp_path: Path) -> None:
    config = tmp_path / "config.ts"
    config.write_text(
        'path_filters: [\n  // "!commented/**",\n  "!kept/**",\n],\n', encoding="utf-8"
    )
    expect_equal(_path_filters(config), ["!kept/**"])


def test_reader_fails_when_the_array_is_missing(tmp_path: Path) -> None:
    config = tmp_path / "config.ts"
    config.write_text("reviews: {}\n", encoding="utf-8")
    with pytest.raises(pytest.fail.Exception, match="no path_filters array"):
        _path_filters(config)
