#!/usr/bin/env python3
# taste-lint: ignore file-size -- pre-existing debt, unlinted before the ADR-119 source classification
"""Select Stage-2 review axes from verified changed paths and diff effects.

``/review`` runs a Stage-1 ``spec-compliance`` gate, then a set of Stage-2
axes.  Running all of them on every change costs review latency and adds
low-signal findings, so this script decides which axes a change actually
needs.  It is a pure function of its arguments: the same paths and effects
always produce the same selection, so the routing is testable instead of
being re-derived by a model on each run.

Two axis families stay in separate output fields, because they load
differently and conflating them misloads a caller-pinned local axis.
**Canonical axes** are discovered from ``references/*.md`` and dispatched with
the ``{stem}`` agent (Claude Code: ``Task``) using ``references/{stem}.md`` as the system
prompt.  **Local-only axes** (see ``LOCAL_AXES``) run by name: the first two as
``Skill(skill="{name}")``, the last two from ``resources/{name}.md``; none has a ``references/{name}.md``
file, so a local axis in the canonical list resolves to a path that does not
exist.  ``spec-compliance`` is the Stage-1 gate: it always runs, is never
reported here, and is excluded from the canonical candidate set.

Selection is additive: one change can match several risk categories and
every matched category contributes its axes.  The one exception is a sol-loop
run log, which matches its own category alone and adds no axis (issue #8125).

Fail-closed rule: when a changed path matches no known risk category, when the
path list is empty or holds nothing but blanks, when a declared diff effect is
not in the known vocabulary, or when a demanded axis has no
``references/{stem}.md`` prompt to load, every canonical candidate is selected,
plus each local axis whose scanner reads a changed path (all four when no
usable path was passed; issue #7031).  An unclassified change gets every
canonical axis, never an empty review, and an incomplete prompt set widens the
review instead of narrowing it.  A demanded axis with no
prompt is reported in ``unresolved_axes`` so it never vanishes from both
``canonical_selected`` and ``skipped``.

EXIT CODES (ADR-035):
    0 - A selection was emitted on stdout as JSON.
    2 - Config error: an unknown pinned axis name, or the references
        directory could not be resolved.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

    # (category, predicate, canonical axes, local axes)
    _RiskRow = tuple[str, Callable[[str], bool], tuple[str, ...], tuple[str, ...]]

# The Stage-1 gate. Runs unconditionally; never a Stage-2 candidate.
STAGE1_AXIS = "spec-compliance"

# One general review always runs (issue #4981 acceptance criterion 2).
ALWAYS_ON_CANONICAL = ("analyst",)

# Run by name (Skill(skill=...) or resources/{name}.md), not references/{stem}.md.
LOCAL_AXES = ("code-qualities-assessment", "doc-accuracy", "golden-principles", "taste-lints")

# Every suffix either local scanner reads, plus the ones only the canonical
# code-quality subagent covers (.rs, .rb, .psd1, .ps1xml). A suffix missing here never matches
# executable-code, so the row cannot contribute code-quality or either scanner,
# and a file that another row already classified is silently reviewed by less
# than it should be: scripts/setup.bash matched toolkit-governance alone and
# skipped taste-lints, which reads .bash, and an .mjs or .cjs hook matched
# agent-artifacts alone and skipped code-qualities-assessment, which reads both.
# .psd1 and .ps1xml carry PowerShell code (a manifest is a hashtable, and
# types.ps1xml embeds ScriptBlock members). Leaving them out made a module
# change fail closed and scan zero files (issue #7004).
_CODE_SUFFIXES = frozenset(
    {
        ".py",
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
        ".cs",
        ".ps1",
        ".psm1",
        ".psd1",
        ".ps1xml",
        ".sh",
        ".bash",
        ".go",
        ".rs",
        ".rb",
        ".java",
    }
)

_DEPENDENCY_MANIFESTS = frozenset(
    {
        "pyproject.toml",
        "uv.lock",
        "poetry.lock",
        "package.json",
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "go.mod",
        "go.sum",
        "cargo.toml",
        "cargo.lock",
        "gemfile",
        "gemfile.lock",
        "directory.packages.props",
        "packages.lock.json",
    }
)

# Whole path words, never bare substrings: "auth" inside "docs/authors.md" and
# "token" inside "src/tokenizer.py" both selected the security axis before.
_SECURITY_WORDS = frozenset(
    {
        "auth",
        "authn",
        "authz",
        "oauth",
        "secret",
        "secrets",
        "credential",
        "credentials",
        "password",
        "passwords",
        "token",
        "tokens",
        "permission",
        "permissions",
        "authentication",
        "authorization",
        "security",
    }
)

# Genuinely prefix-shaped: every real spelling starts with these ("sanitize",
# "sanitizer", "sanitization"; "cryptography", "cryptographic").
_SECURITY_WORD_PREFIXES = ("sanitiz", "crypto")

# Directory-shaped and filename-shaped CI markers. The bare token "release"
# used to match "docs/release-notes.md"; a deploy or release surface is a
# directory or a workflow filename, so match those shapes instead.
_CI_PATH_TOKENS = (".github/workflows/", ".github/actions/")
_CI_DIRECTORIES = frozenset({"deploy", "release"})
_CI_FILENAMES = frozenset(
    {
        "dockerfile",
        "lefthook.yml",
        "lefthook.yaml",
        "release.yml",
        "release.yaml",
        "deploy.yml",
        "deploy.yaml",
    }
)
_CI_FILENAME_PREFIXES = ("dockerfile.", "docker-compose", "deploy.")
_CI_FILENAME_SUFFIXES = (".tf", ".tfvars")

# Word boundary inside one path segment: any run of non-alphanumeric bytes.
_WORD_SPLIT = re.compile(r"[^a-z0-9]+")

# Every set below is matched as a whole path segment, whole basename, or whole
# name segment, for the reason _SECURITY_WORDS is whole words. Bare substrings
# over-fired and under-fired at once, and the under-fire is the expensive half:
# the path still classifies as something else, so fail_closed stays false and
# the missing axis reads as a deliberate skip. resources/axis-selection.md,
# "Risk categories", carries the measured cases behind each set.
_TYPE_API_STEMS = frozenset({"types", "api", "models", "schema", "protocols", "interfaces"})
_TYPE_API_DIRECTORIES = frozenset({"schemas", "interfaces"})
_TYPE_API_SUFFIXES = (".d.ts", ".proto")
_TEST_NAME_PREFIXES = ("test_", "test.")
_TEST_NAME_INFIXES = (".test.", ".tests.", ".spec.", "_test.", "_tests.", "_spec.")
_TEST_DIRECTORIES = frozenset({"tests", "fixtures"})
# pytest loads these by exact filename regardless of a test_/_test spelling.
_TEST_EXACT_FILENAMES = frozenset({"conftest.py"})
_AGENT_ARTIFACT_DIRECTORIES = frozenset({"skills", "agents", "hooks", "prompts", "commands"})
_AGENT_ARTIFACT_FILENAMES = frozenset({"skill.md"})
# The four file-type domains golden-principles actually checks, mirroring
# scan_principles._is_applicable and the *_PATH_MARKER constants in scan_principles_core.py.
# GP-001 covers .sh/.bash anywhere, GP-003 SKILL.md under .claude/skills/,
# GP-004 .md under .claude/agents/ except CLAUDE.md, and GP-005/GP-006
# .yml/.yaml under .github/workflows/. Selecting on any broader notion of
# "toolkit artifact" buys a scan with zero applicable rules; selecting on any
# narrower one drops a real violation, which is what happened to
# scripts/install.sh.
_GP_SCRIPT_SUFFIXES = (".sh", ".bash")
_GP_WORKFLOW_SUFFIXES = (".yml", ".yaml")
_GP_SKILL_FILENAME = "skill.md"
_GP_AGENT_EXCLUDED_FILENAME = "claude.md"
# These markers match segments of a caller-supplied changed-file path, they do
# not resolve anything on disk, so the vendor-portability ratchet's concern
# does not apply. The root is a named constant so the pair is never spelled as
# an adjacent ".claude", "skills" literal, which that ratchet reads as a
# hard-coded upstream path (issue #2050).
_TOOLKIT_ROOT_SEGMENT = ".claude"
_GP_SKILLS_MARKER = (_TOOLKIT_ROOT_SEGMENT, "skills")
_GP_AGENTS_MARKER = (_TOOLKIT_ROOT_SEGMENT, "agents")
_GP_WORKFLOWS_MARKER = (".github", "workflows")
_DECISION_DIRECTORIES = frozenset({"architecture", "decisions"})
_ROADMAP_DIRECTORIES = frozenset({"roadmap", "planning", "specs"})
# Verbatim legal text: a license, notice, or copying file carries no behavior
# and no claim a scanner can check. Matched as a whole lowercased basename, so
# `LICENSE-extra.bin` and `licenses/MIT` stay unclassified (issue #7280).
_LEGAL_NOTICE_FILENAMES = frozenset(
    f"{stem}{suffix}"
    for stem in ("license", "notice", "copying", "third-party-notices")
    for suffix in ("", ".md", ".txt")
)
# One committed record per sol-loop round (issue #8125). Canonical source:
# `write_run_log` in that skill's sol_ledger.py, which names the file
# `{stamp}-{label}-r{round}-{status}[-{n}].json`; the tests build names with it.
# No path here: another Hermes pack ships that skill. Anchored to the
# default artifact root and matched whole against the lowercased path, so any
# other file in that directory gets the other rows, or fails closed.
_SOL_LOOP_RUN_LOG = re.compile(
    r"\.project-toolkit/metrics/sol-loop/"
    r"\d{8}t\d{6}z-[a-z0-9_.-]+-r\d+-[a-z]+(?:-\d+)?\.json"
)
_SOL_LOOP_CATEGORY = "sol-loop-run-logs"
# Categories no axis claims on purpose. The always-on analyst and the Stage-1
# spec-compliance gate still review them, so unreviewable_paths must not read
# the empty axis lists as "reviewed by nobody".
_AXIS_FREE_CATEGORIES = frozenset({"legal-notices", _SOL_LOOP_CATEGORY})


def _norm(path: str) -> str:
    """Normalize a changed path for matching: posix separators, lowercase."""
    return path.replace("\\", "/").strip().lower()


def _segments(path: str) -> list[str]:
    """Return the non-empty path segments of a normalized path."""
    return [segment for segment in path.split("/") if segment]


def _words(path: str) -> set[str]:
    """Split a normalized path into alphanumeric words.

    ``src/auth/session.py`` yields ``{src, auth, session, py}``; the word set
    is what security matching tests, so ``docs/authors.md`` (``authors``) and
    ``src/tokenizer.py`` (``tokenizer``) no longer match ``auth``/``token``.
    """
    return {word for segment in _segments(path) for word in _WORD_SPLIT.split(segment) if word}


def _is_test_path(path: str) -> bool:
    # [:-1] drops the filename, so a file named "fixtures" is not a directory
    # of them, and a repo-root "tests/" or "fixtures/" directory still counts.
    segments = _segments(path)
    name = segments[-1] if segments else ""
    return (
        bool(_TEST_DIRECTORIES & set(segments[:-1]))
        or name in _TEST_EXACT_FILENAMES
        or name.startswith(_TEST_NAME_PREFIXES)
        or any(infix in name for infix in _TEST_NAME_INFIXES)
    )


def _is_security_path(path: str) -> bool:
    words = _words(path)
    return (
        path.rsplit("/", 1)[-1].startswith(".env")
        or ".env." in path
        or bool(words & _SECURITY_WORDS)
        or any(word.startswith(_SECURITY_WORD_PREFIXES) for word in words)
    )


def _is_dependency_path(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    # A .psd1 module manifest declares RequiredModules and RequiredAssemblies,
    # the PowerShell counterpart of a .csproj.
    return (
        name in _DEPENDENCY_MANIFESTS
        or name.endswith((".csproj", ".psd1"))
        or (name.startswith("requirements") and name.endswith(".txt"))
    )


def _is_ci_deploy_path(path: str) -> bool:
    # startswith (not substring): trailing / ensures segment alignment.
    name = path.rsplit("/", 1)[-1]
    return (
        any(path.startswith(token) for token in _CI_PATH_TOKENS)
        or name in _CI_FILENAMES
        or name.startswith(_CI_FILENAME_PREFIXES)
        or name.endswith(_CI_FILENAME_SUFFIXES)
        or bool(_CI_DIRECTORIES & set(_segments(path)[:-1]))
    )


def _is_type_or_api_path(path: str) -> bool:
    segments = _segments(path)
    name = segments[-1] if segments else ""
    stem, dot, suffix = name.rpartition(".")
    return (
        bool(_TYPE_API_DIRECTORIES & set(segments[:-1]))
        or name.endswith(_TYPE_API_SUFFIXES)
        or (bool(dot) and stem in _TYPE_API_STEMS and f".{suffix}" in _CODE_SUFFIXES)
    )


def _is_agent_artifact_path(path: str) -> bool:
    # [:-1] drops the filename, so a file named "skills" is not a directory of
    # them (same convention as _is_ci_deploy_path above).
    segments = _segments(path)
    return bool(segments and segments[-1] in _AGENT_ARTIFACT_FILENAMES) or bool(
        _AGENT_ARTIFACT_DIRECTORIES & set(segments[:-1])
    )


def _has_contiguous_segments(segments: list[str], marker: tuple[str, ...]) -> bool:
    """Return True when marker appears as contiguous path segments."""
    width = len(marker)
    return any(
        tuple(segments[index : index + width]) == marker
        for index in range(len(segments) - width + 1)
    )


def _is_toolkit_artifact_path(path: str) -> bool:
    """Classify a path as toolkit governance, mirroring the GP scanner's domain.

    Canonical source: `.claude/skills/review/scripts/scan_principles.py`,
    function `_is_applicable`. Its contract, quoted verbatim:

        suffix = Path(filepath).suffix
        name = Path(filepath).name

        return (
            suffix in {".sh", ".bash"}
            or (name == "SKILL.md" and _has_path_parts(filepath, _SKILLS_PATH_PARTS))
            or (
                suffix == ".md"
                and _has_path_parts(filepath, _AGENTS_PATH_PARTS)
                and name != "CLAUDE.md"
            )
            or (suffix in {".yml", ".yaml"} and _has_path_parts(filepath, _WORKFLOWS_PATH_PARTS))
        )

    The markers it tests are `.claude/skills/`, `.claude/agents/`, and
    `.github/workflows/` (`_SKILLS_PATH_MARKER`, `_AGENTS_PATH_MARKER`,
    `_WORKFLOWS_PATH_MARKER` in `scan_principles_core.py`), matched as
    contiguous path components.

    Stricter/looser/different than canonical
    ---------------------------------------
    Different in case handling, and only there. `classify_paths` lowercases
    every path through `_norm` before any predicate sees it, so this function
    compares lowercased literals while the canonical compares `"SKILL.md"` and
    `"CLAUDE.md"` as written. Consequences in both directions:

    - Looser: `.CLAUDE/SKILLS/review/SKILL.MD` classifies here and would not be
      applicable to the scanner.
    - Stricter: `.claude/agents/Claude.md` is excluded here (it folds to the
      excluded name) and would be applicable to the scanner.

    The fold is deliberate and stays: this predicate feeds category reporting
    and the eight canonical-axis rows, which have no scanner behind them and
    should match case-insensitively. Axis routing does not rely on it. The
    local `golden-principles` axis is gated separately by
    `_golden_principles_reads`, which mirrors the canonical casing exactly, so
    the looser direction above cannot select an axis the scanner would skip.
    """
    segments = _segments(path)
    if not segments:
        return path.endswith(_GP_SCRIPT_SUFFIXES)
    name = segments[-1]
    return (
        path.endswith(_GP_SCRIPT_SUFFIXES)
        or (name == _GP_SKILL_FILENAME and _has_contiguous_segments(segments, _GP_SKILLS_MARKER))
        or (
            name.endswith(".md")
            and name != _GP_AGENT_EXCLUDED_FILENAME
            and _has_contiguous_segments(segments, _GP_AGENTS_MARKER)
        )
        or (
            name.endswith(_GP_WORKFLOW_SUFFIXES)
            and _has_contiguous_segments(segments, _GP_WORKFLOWS_MARKER)
        )
    )


def _is_decision_doc_path(path: str) -> bool:
    segments = _segments(path)
    return bool(segments and segments[-1].startswith("adr-")) or bool(
        _DECISION_DIRECTORIES & set(segments[:-1])
    )


def _is_roadmap_doc_path(path: str) -> bool:
    return bool(_ROADMAP_DIRECTORIES & set(_segments(path)[:-1]))


def _is_legal_notice_path(path: str) -> bool:
    segments = _segments(path)
    return bool(segments) and segments[-1] in _LEGAL_NOTICE_FILENAMES


def _is_sol_loop_run_path(path: str) -> bool:
    return _SOL_LOOP_RUN_LOG.fullmatch(path) is not None


def _is_docs_path(path: str) -> bool:
    """Match what doc-accuracy actually inventories: Markdown.

    Its DOC_GLOBS is ["docs/**/*.md", "**/*.md"], so .mdx, .rst, and .txt are
    never read. Claiming them here selected the axis for a file it would not
    open, and the resulting empty scan gated PASS. Leaving them out drops them
    through to unclassified, which fails the run closed onto the full axis set
    rather than handing a text change to nobody.
    """
    return path.endswith(".md")


def _is_code_path(path: str) -> bool:
    return any(path.endswith(suffix) for suffix in _CODE_SUFFIXES)


# Every local axis is one scanner, and a scanner reads only the files its own
# source accepts. Routing an axis at a change whose files that scanner skips
# gives a run over zero files, which adapt_local_axis_verdict reports as
# UNKNOWN, so the axis can never reach PASS and the review cannot finish. The
# predicates below mirror each scanner's acceptance test, casing included,
# against the path as git reports it rather than the lowercased form the
# category predicates match.

# Canonical source: .claude/skills/code-qualities-assessment/scripts/assess.py,
# dict `_LANGUAGE_BY_SUFFIX`, read through `_LANGUAGE_BY_SUFFIX.get(
# file_path.suffix.lower())`. The `.lower()` is why this mirror folds case.
# Divergence: none. Absent on purpose because the canonical map has no entry
# for them: .ps1xml, .sh, .bash, .rs, .rb. Parity is asserted against the dict
# itself in tests/skills/review/test_select_axes_scanner_capability.py.
_ASSESS_SUFFIXES = frozenset(
    {
        ".py",
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
        ".cs",
        ".java",
        ".go",
        ".ps1",
        ".psm1",
        ".psd1",
    }
)
# Canonical source: .claude/skills/review/scripts/taste_lints.py, set
# `SCANNABLE_EXTENSIONS`, read through `Path(filepath).suffix in
# SCANNABLE_EXTENSIONS`. No case folding there, so this mirror does not fold
# either. Divergence: none. The canonical set has no entry for TypeScript,
# JavaScript, C#, Go, Rust, Ruby, or Java. Parity is asserted against the set
# itself in tests/skills/review/test_select_axes_scanner_capability.py.
_TASTE_LINT_SUFFIXES = frozenset(
    {".py", ".ps1", ".psm1", ".sh", ".bash", ".yml", ".yaml", ".md", ".json"}
)
# Canonical source: .claude/skills/test/scripts/doc_accuracy.py,
# `DOC_GLOBS = ["docs/**/*.md", "**/*.md"]`, quoted verbatim. Markdown only,
# and fnmatch applies those globs case-sensitively, so .mdx, .rst, and .txt are
# never inventoried. Divergence: none. The literal is asserted unchanged in
# tests/skills/review/test_select_axes_scanner_capability.py, so widening the
# canonical list reds that test instead of silently drifting from this one.
_DOC_ACCURACY_SUFFIXES = frozenset({".md"})
# /review runs doc-accuracy with `--same-pr --diff-base`, which reads the changed
# hunks of more than DOC_GLOBS: Markdown and `.tmpl` lines, JSON and YAML string
# values, and Python docstrings and comments. Canonical source:
# .claude/skills/test/scripts/same_pr.py, `PROSE_SUFFIXES`,
# `DATA_SUFFIXES`, and `.py` (the one code suffix that carries prose). Matched
# case-sensitively, like DOC_GLOBS. Divergence: none. Parity is asserted against
# those constants in tests/skills/review/test_select_axes_scanner_capability.py.
_DOC_ACCURACY_SAME_PR_SUFFIXES = frozenset(
    {".md", ".mdx", ".tmpl", ".json", ".yaml", ".yml", ".py"}
)
# The subset of those suffixes that holds prose without being code. A changed
# file of one of these beside any changed code file routes doc-accuracy.
_DOC_ACCURACY_PROSE_ONLY_SUFFIXES = frozenset({".md", ".mdx", ".tmpl", ".json", ".yaml", ".yml"})
# Same file, `_GIT_EXCLUDE_DIRS`, quoted verbatim. /review always runs the
# scanner with `--diff-base`, which forces git mode: the inventory comes from
# `git ls-files` and drops only these two directories. The walk-mode
# `EXCLUDE_DIRS` (build, bin, dist, ...) does not apply, so a tracked
# `build/AGENTS.md` is read (issue #6202). Mirroring the walk-mode set here
# made deep review skip doc-accuracy for such a file.
_DOC_ACCURACY_EXCLUDED_DIRS = frozenset({".git", ".doc-accuracy"})
# scan_principles._is_applicable compares these two names literally. The
# classifier above matches them lowercased; this mirror keeps the real casing.
_GP_SCANNER_SKILL_FILENAME = "SKILL.md"
_GP_SCANNER_EXCLUDED_FILENAME = "CLAUDE.md"


def _posix(path: str) -> str:
    """Normalize separators without folding case, unlike ``_norm``."""
    return path.replace("\\", "/").strip()


def _suffix(path: str) -> str:
    return PurePosixPath(path).suffix


def _assess_reads(path: str) -> bool:
    """Return True when assess.py would score *path*.

    Mirrors `_LANGUAGE_BY_SUFFIX` in
    `.claude/skills/code-qualities-assessment/scripts/assess.py`; see the
    constant above for the quoted contract and the divergence note.
    """
    return _suffix(path).lower() in _ASSESS_SUFFIXES


def _taste_lints_reads(path: str) -> bool:
    """Return True when taste_lints.py would scan *path*.

    Mirrors `SCANNABLE_EXTENSIONS` in
    `.claude/skills/review/scripts/taste_lints.py`; see the constant above
    for the quoted contract and the divergence note.
    """
    return _suffix(path) in _TASTE_LINT_SUFFIXES


def _doc_accuracy_reads(path: str) -> bool:
    """Return True when `doc_accuracy.py --same-pr` would read *path*.

    Mirrors `DOC_GLOBS` and the git-mode `_GIT_EXCLUDE_DIRS` in
    `.claude/skills/test/scripts/doc_accuracy.py`, widened to the
    same-PR suffixes (`_DOC_ACCURACY_SAME_PR_SUFFIXES`) because /review always
    passes `--same-pr`. The suffix alone is not enough: git mode still drops
    `.git/` and `.doc-accuracy/`. A tracked `build/AGENTS.md` is read, because
    git mode skips the walk-mode `EXCLUDE_DIRS`.
    """
    if _suffix(path) not in _DOC_ACCURACY_SAME_PR_SUFFIXES:
        return False
    return not (_DOC_ACCURACY_EXCLUDED_DIRS & set(_segments(path)[:-1]))


def _routes_doc_accuracy_by_combination(paths: Sequence[str]) -> list[str]:
    """Return the prose paths that, beside any code path, route doc-accuracy.

    A changed prose path doc-accuracy reads plus a changed code path is the
    shape where prose can drift from the code beside it (`--same-pr`), even
    when the prose is a `.tmpl`, `.json`, or `.yaml` that no risk row claims.
    """
    if not any(_is_code_path(_norm(raw)) for raw in paths if _norm(raw)):
        return []
    return [
        raw
        for raw in paths
        if _suffix(_posix(raw)) in _DOC_ACCURACY_PROSE_ONLY_SUFFIXES
        and _doc_accuracy_reads(_posix(raw))
    ]


def _golden_principles_reads(path: str) -> bool:
    """Return True when the GP scanner would treat *path* as applicable.

    Canonical source: `.claude/skills/review/scripts/scan_principles.py`,
    function `_is_applicable`, quoted verbatim in `_is_toolkit_artifact_path`
    above. Markers come from `scan_principles_core.py`: `.claude/skills/`,
    `.claude/agents/`, `.github/workflows/`, matched as contiguous components
    by `_has_path_parts`.

    Stricter/looser/different than canonical
    ---------------------------------------
    No behavioral divergence. This is the case-preserving mirror, so it is fed
    the path as git reports it rather than the lowercased form the classifier
    uses. `tests/skills/review/test_select_axes_scanner_capability.py`
    asserts parity against the canonical function itself across a path table
    that includes the case variants, so drift in either reds that test rather
    than living in this comment.
    """
    segments = _segments(_posix(path))
    name = segments[-1] if segments else ""
    return bool(segments) and (
        name.endswith(_GP_SCRIPT_SUFFIXES)
        or (
            name == _GP_SCANNER_SKILL_FILENAME
            and _has_contiguous_segments(segments, _GP_SKILLS_MARKER)
        )
        or (
            name.endswith(".md")
            and name != _GP_SCANNER_EXCLUDED_FILENAME
            and _has_contiguous_segments(segments, _GP_AGENTS_MARKER)
        )
        or (
            name.endswith(_GP_WORKFLOW_SUFFIXES)
            and _has_contiguous_segments(segments, _GP_WORKFLOWS_MARKER)
        )
    )


_LOCAL_SCANNER_READS: dict[str, Callable[[str], bool]] = {
    "code-qualities-assessment": _assess_reads,
    "doc-accuracy": _doc_accuracy_reads,
    "golden-principles": _golden_principles_reads,
    "taste-lints": _taste_lints_reads,
}


def _without_run_logs(paths: Sequence[str]) -> list[str]:
    """Drop sol-loop run logs from the paths that route a local axis.

    A run log is JSON, so doc-accuracy can read it. Left in, it would route
    that axis beside code, or keep it for an effect no other path supports.
    Deep and fail-closed runs ignore the filtered list: they review every path.

    Returns:
        The remaining paths, in their original order and spelling.
    """
    return [raw for raw in paths if not _is_sol_loop_run_path(_norm(raw))]


def routed_local_paths(paths: Sequence[str]) -> dict[str, list[str]]:
    """Map each local axis to the changed paths whose category routed it."""
    routed: dict[str, list[str]] = {}
    for raw in paths:
        normalized = _norm(raw)
        if not normalized:
            continue
        for _category, _predicate, _canonical, local_axes in _matched_rows(normalized):
            for axis in local_axes:
                routed.setdefault(axis, []).append(raw)
    return routed


def scannable_local_axes(paths: Sequence[str]) -> set[str]:
    """Local axes whose scanner reads a path that actually routed them.

    Asking whether the scanner reads any changed path is not enough. With
    `README.md` and `src/main.rs`, only the Rust file routes taste-lints, and
    only the README is readable by it, so a whole-list question keeps the axis
    and it reports PASS over a file that never selected it while skipping the
    one that did. Only `_RISK_TABLE` paths are judged here. An axis routed by a
    diff effect or by the prose-and-code combination has no single routing path,
    so `select_axes` asks `readable_local_axes` about every path except sol-loop
    run logs for those.
    """
    return {
        axis
        for axis, axis_paths in routed_local_paths(paths).items()
        if any(_LOCAL_SCANNER_READS[axis](_posix(path)) for path in axis_paths)
    }


def readable_local_axes(paths: Sequence[str]) -> set[str]:
    """Local axes whose scanner reads at least one of *paths*.

    Deep and fail-closed runs use this whole-list question on purpose. Neither
    routes an axis by category, so every changed path is in scope for every
    axis, and the only question left is whether the scanner can read any of
    them. A path the scanner cannot read stays covered by the canonical axes,
    which both modes always run in full.
    """
    return {
        axis
        for axis in LOCAL_AXES
        if any(_LOCAL_SCANNER_READS[axis](_posix(path)) for path in paths if _norm(path))
    }


# Ordered risk table. Each row is (category, predicate, canonical axes, local
# axes). Every row whose predicate matches contributes its axes, so a single
# path can select several axes and several paths accumulate. A sol-loop run log
# is the exception: `_matched_rows` gives it its own row alone.
_RISK_TABLE: tuple[_RiskRow, ...] = (
    ("tests-or-fixtures", _is_test_path, ("qa",), ()),
    ("auth-secrets-execution", _is_security_path, ("security",), ()),
    ("dependencies", _is_dependency_path, ("security", "devops"), ()),
    ("ci-deploy-artifacts", _is_ci_deploy_path, ("devops", "security"), ()),
    ("types-or-public-api", _is_type_or_api_path, ("architect",), ()),
    ("agent-artifacts", _is_agent_artifact_path, ("agent-safety",), ()),
    ("decision-records", _is_decision_doc_path, ("decision-rigor",), ()),
    ("roadmap-or-spec-docs", _is_roadmap_doc_path, ("roadmap",), ()),
    ("docs-and-instructions", _is_docs_path, (), ("doc-accuracy",)),
    ("legal-notices", _is_legal_notice_path, (), ()),
    (_SOL_LOOP_CATEGORY, _is_sol_loop_run_path, (), ()),
    (
        "executable-code",
        _is_code_path,
        ("code-quality",),
        ("code-qualities-assessment", "taste-lints"),
    ),
    ("toolkit-governance", _is_toolkit_artifact_path, (), ("golden-principles",)),
)


def _matched_rows(normalized: str) -> list[_RiskRow]:
    """Return the risk rows that claim one normalized path.

    A sol-loop run log matches its own row alone. Its filename carries the
    branch name, so `...-precommit-security-r1-ok.json` would otherwise match
    `auth-secrets-execution` on a word that describes no change.

    Returns:
        The matching rows in table order, or an empty list.
    """
    rows = [row for row in _RISK_TABLE if row[1](normalized)]
    return [row for row in rows if row[0] == _SOL_LOOP_CATEGORY] or rows


# The 12 diff effects the caller verified in the diff body, which no path glob
# can see. An effect outside this vocabulary fails closed. The execution,
# untrusted-input, artifact, and rollback rows of issue #4981 live here rather
# than in _RISK_TABLE: they name what a diff does, not what a path is called,
# and matching them as path words measured as pure noise. Counts in
# resources/axis-selection.md, "Diff-effect mapping".
_EFFECT_TABLE: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "command-execution": (("security",), ()),
    "untrusted-input": (("security",), ()),
    "artifact-or-rollback": (("devops", "security"), ()),
    "error-handling": (("reliability", "qa"), ()),
    "type-change": (("architect",), ()),
    "public-api": (("architect",), ()),
    "integration-point": (("reliability",), ()),
    "new-code-path": (("observability",), ()),
    "dependency-change": (("security", "devops"), ()),
    "agent-behavior": (("agent-safety",), ()),
    "decision-record": (("decision-rigor",), ()),
    "comments-or-docstrings": (("code-quality",), ("doc-accuracy",)),
}

_COMBINATION_SOURCE = "prose-and-code"
_SKIP_REASON = "skipped - no changed path or diff effect matched this axis"
_UNREADABLE_REASON = "skipped - no changed file this axis's scanner reads"
_FAIL_CLOSED_REASON = "selected - fail-closed: change could not be classified"
_UNRESOLVED_REASON = "selected - fail-closed: a demanded axis has no prompt to load"
_DEEP_REASON = "selected - deep review requested"
_ALWAYS_ON_REASON = "selected - always-on"
_PINNED_REASON = "selected - caller-pinned always-on"


def _blanket_reason(
    unclassified: Sequence[str],
    unknown_effects: Sequence[str],
    usable_paths: Sequence[str],
    unresolved: Sequence[str],
) -> str:
    """Return the reason recorded on every axis a deep or fail-closed run selects.

    Fail-closed wins over deep: a deep run that fails closed says so on every
    axis it selects, so the reader sees why the run did not narrow by category.
    """
    if unclassified or unknown_effects or not usable_paths:
        return _FAIL_CLOSED_REASON
    if unresolved:
        return _UNRESOLVED_REASON
    return _DEEP_REASON


def discover_canonical_axes(references_dir: Path) -> list[str]:
    """Return the Stage-2 canonical axis stems found in *references_dir*.

    The directory is the source of truth: adding ``references/{stem}.md``
    enrolls an axis with no edit here. ``spec-compliance`` is the Stage-1
    gate and is excluded.
    """
    stems = sorted(p.stem for p in references_dir.glob("*.md"))
    return [stem for stem in stems if stem != STAGE1_AXIS]


def unreviewable_paths(paths: Sequence[str]) -> list[str]:
    """Paths whose every contributed axis is a local axis no scanner reads.

    Narrowing a local axis to what its scanner can read is safe only while some
    other axis still covers the path. `executable-code` also contributes the
    canonical `code-quality` subagent, so dropping both scanners for a Rust file
    still leaves it reviewed. `docs-and-instructions` and `toolkit-governance`
    contribute local axes alone, so dropping theirs leaves nobody: a
    `.doc-accuracy/notes.md` or a `README.MD` would be classified, skipped by every
    axis that claimed it, and reviewed by no axis at all. Those paths are
    reported so the caller fails the run closed, which selects every canonical
    axis. The local scanner that claimed them still cannot read them, so the
    fail-closed narrowing skips it with a reason rather than scanning zero files into an UNKNOWN that
    blocks PASS forever (issue #7031). The canonical axes are their review.
    """
    stranded: list[str] = []
    for raw in paths:
        normalized = _norm(raw)
        if not normalized:
            continue
        # Per path, not per run: a sibling that doc-accuracy can read does not
        # make this one readable, and asking globally let a stranded path hide
        # behind a covered one in the same diff.
        posix = _posix(raw)
        covered = any(
            category in _AXIS_FREE_CATEGORIES
            or bool(canonical_axes)
            or any(_LOCAL_SCANNER_READS[axis](posix) for axis in local_axes)
            for category, _predicate, canonical_axes, local_axes in _matched_rows(normalized)
        )
        if not covered:
            stranded.append(raw)
    return stranded


def classify_paths(paths: Sequence[str]) -> tuple[list[str], list[str]]:
    """Split *paths* into matched risk categories and unclassified paths."""
    categories: list[str] = []
    unclassified: list[str] = []
    for raw in paths:
        normalized = _norm(raw)
        if not normalized:
            continue
        rows = _matched_rows(normalized)
        if not rows:
            unclassified.append(raw)
        categories += [row[0] for row in rows if row[0] not in categories]
    return categories, unclassified


def _contributions(
    categories: Iterable[str], effects: Sequence[str]
) -> tuple[dict[str, list[str]], dict[str, list[str]], list[str]]:
    """Map each axis to the categories and effects that selected it."""
    canonical: dict[str, list[str]] = {}
    local: dict[str, list[str]] = {}
    unknown: list[str] = []

    def record(bucket: dict[str, list[str]], axes: Iterable[str], source: str) -> None:
        for axis in axes:
            bucket.setdefault(axis, []).append(source)

    wanted = set(categories)
    for category, _predicate, canonical_axes, local_axes in _RISK_TABLE:
        if category in wanted:
            record(canonical, canonical_axes, category)
            record(local, local_axes, category)

    for effect in effects:
        key = _norm(effect)
        if key not in _EFFECT_TABLE:
            unknown.append(effect)
            continue
        entry = _EFFECT_TABLE[key]
        record(canonical, entry[0], f"effect:{key}")
        record(local, entry[1], f"effect:{key}")

    return canonical, local, unknown


class AxisSelection(TypedDict):
    """The JSON object ``select_axes`` returns."""

    mode: str
    stage1_axis: str
    fail_closed: bool
    matched_categories: list[str]
    unclassified_paths: list[str]
    unknown_effects: list[str]
    unresolved_axes: list[str]
    canonical_selected: list[str]
    local_selected: list[str]
    selection_reasons: dict[str, str]
    skipped: dict[str, str]


def _blanket_selection(
    canonical_candidates: Sequence[str],
    usable_paths: Sequence[str],
    blanket: str,
    unresolved_axes: Sequence[str],
) -> tuple[set[str], set[str], dict[str, str], set[str]]:
    """Select axes for a deep or fail-closed run: every canonical axis, readable local axes.

    Returns:
        Tuple of the canonical axes, the local axes, the reason for each selected axis, and
        the local axes no scanner can read.
    """
    canonical_selected = set(canonical_candidates)
    local_selected = set(LOCAL_AXES)
    unreadable_local: set[str] = set()
    if usable_paths:
        # The caller passes only verified diff paths (SKILL.md tells a
        # caller unsure of them to pass none), so a local scanner that
        # reads none of them is skipped with a reason rather than run over
        # zero files. That run reports UNKNOWN, which no fix round can
        # clear, so the change could never reach PASS: issue #7004 for
        # deep, issue #7031 for fail-closed. Failing closed on an
        # unclassified path, an unknown effect, or an unresolved axis
        # leaves the path list itself trustworthy, and no effect routes a
        # local axis. Every canonical axis still runs, which keeps this the
        # superset of CI: CI runs no local axis. With no usable path there
        # is nothing to narrow against, so all four local axes run.
        local_selected = readable_local_axes(usable_paths)
        unreadable_local = set(LOCAL_AXES) - local_selected
    reasons = {
        axis: _UNRESOLVED_REASON if axis in unresolved_axes else blanket
        for axis in canonical_selected | local_selected | set(unresolved_axes)
    }
    return canonical_selected, local_selected, reasons, unreadable_local


def _risk_selection(
    canonical_sources: Mapping[str, list[str]],
    local_sources: Mapping[str, list[str]],
    usable_paths: Sequence[str],
) -> tuple[set[str], set[str], dict[str, str], set[str]]:
    """Select axes for a risk run from the categories and effects that routed them.

    Returns:
        Tuple of the canonical axes, the local axes, the reason for each selected axis, and
        the routed local axes no scanner can read.
    """
    # unresolved_axes is empty on this branch (a demanded axis with no
    # prompt fails closed), so every demanded axis is a candidate.
    canonical_selected = set(canonical_sources)
    # A routed local axis still needs a file its own scanner reads. The
    # risk rows are coarser than the scanners behind them: executable-code
    # covers .rs and .rb that neither scanner scores, and
    # docs-and-instructions covers .mdx, .rst, and .txt that doc-accuracy
    # never inventories. Selecting those anyway yields a scan over zero
    # files, which reports UNKNOWN, and an UNKNOWN axis blocks a PASS just
    # as a skipped one does without saying why. Skipping names the reason.
    # Deep and fail-closed narrow by scanner reads alone
    # (readable_local_axes), since neither routes an axis by category.
    routed_local = set(local_sources) & set(LOCAL_AXES)
    # An effect or the prose-and-code combination names no path, so the
    # whole-list question applies to them; a path-routed axis keeps the
    # stricter per-routing-path one.
    pathless = {
        axis
        for axis in routed_local
        if any(
            src.startswith("effect:") or src == _COMBINATION_SOURCE for src in local_sources[axis]
        )
    }
    local_selected = (routed_local & scannable_local_axes(usable_paths)) | (
        pathless & readable_local_axes(usable_paths)
    )
    reasons = {
        axis: _ALWAYS_ON_REASON
        if axis in ALWAYS_ON_CANONICAL
        else "selected - " + ", ".join(canonical_sources[axis])
        for axis in canonical_selected | set(ALWAYS_ON_CANONICAL)
    }
    reasons.update(
        {axis: "selected - " + ", ".join(local_sources[axis]) for axis in local_selected}
    )
    canonical_selected.update(ALWAYS_ON_CANONICAL)
    return canonical_selected, local_selected, reasons, routed_local - local_selected


def select_axes(
    changed_paths: Sequence[str],
    canonical_candidates: Sequence[str],
    effects: Sequence[str] = (),
    pinned: Sequence[str] = (),
    *,
    deep: bool = False,
) -> AxisSelection:
    """Return the axis selection for one change.

    ``canonical_candidates`` is the discovered Stage-2 set. ``pinned`` may
    name either a canonical or a local axis; each is routed to its own
    family so a pinned local axis is never loaded as a canonical prompt.
    """
    # classify_paths drops an empty-after-trimming entry rather than calling it
    # unclassified, so judging emptiness on the raw list let ["", "   "] reach
    # the risk branch with nothing matched and narrow to analyst alone.
    usable_paths = [raw for raw in changed_paths if _norm(raw)]
    categories, unclassified = classify_paths(changed_paths)
    # A path every claiming axis then skips is reviewed by nobody, which is the
    # unclassified case wearing a category. Fold it in so the run fails closed.
    unclassified += [raw for raw in unreviewable_paths(usable_paths) if raw not in unclassified]
    canonical_sources, local_sources, unknown_effects = _contributions(categories, effects)
    if _routes_doc_accuracy_by_combination(_without_run_logs(usable_paths)):
        local_sources.setdefault("doc-accuracy", []).append(_COMBINATION_SOURCE)

    # A demanded canonical axis with no references/{stem}.md prompt cannot be
    # dispatched. Report it rather than dropping it from both output lists.
    demanded = set(canonical_sources) | set(ALWAYS_ON_CANONICAL)
    unresolved_axes = sorted(demanded - set(canonical_candidates))

    fail_closed = bool(unclassified or unknown_effects or unresolved_axes) or not usable_paths
    if deep or fail_closed:
        blanket = _blanket_reason(unclassified, unknown_effects, usable_paths, unresolved_axes)
        canonical_selected, local_selected, reasons, unreadable_local = _blanket_selection(
            canonical_candidates, usable_paths, blanket, unresolved_axes
        )
    else:
        canonical_selected, local_selected, reasons, unreadable_local = _risk_selection(
            canonical_sources, local_sources, _without_run_logs(usable_paths)
        )

    for axis in pinned:
        if axis in LOCAL_AXES:
            local_selected.add(axis)
        else:
            canonical_selected.add(axis)
        reasons[axis] = _PINNED_REASON

    skipped = {
        axis: _UNREADABLE_REASON if axis in unreadable_local else _SKIP_REASON
        for axis in list(canonical_candidates) + list(LOCAL_AXES)
        if axis not in canonical_selected and axis not in local_selected
    }

    return {
        "mode": "deep" if deep else "risk",
        "stage1_axis": STAGE1_AXIS,
        "fail_closed": fail_closed and not deep,
        "matched_categories": categories,
        "unclassified_paths": unclassified,
        "unknown_effects": unknown_effects,
        "unresolved_axes": unresolved_axes,
        "canonical_selected": sorted(canonical_selected),
        "local_selected": sorted(local_selected),
        "selection_reasons": dict(sorted(reasons.items())),
        "skipped": dict(sorted(skipped.items())),
    }


def _default_references_dir() -> Path:
    """Resolve ``references/`` next to this script, in either layout.

    The script ships inside the skill directory, so its own location anchors
    the lookup in both the source project and a vendored plugin install.
    """
    return Path(__file__).resolve().parent.parent / "references"


_HELP_EPILOG = """\
examples:
  %(prog)s --changed-path src/app.py
  %(prog)s --changed-path src/app.py --changed-path docs/guide.md --deep

exit codes:
  0  selection emitted on stdout as JSON
  2  unknown pinned axis name, or the references directory could not be resolved
"""


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--changed-path",
        action="append",
        default=[],
        metavar="PATH",
        help="A path from the verified three-dot diff. Repeatable.",
    )
    parser.add_argument(
        "--effect",
        action="append",
        default=[],
        metavar="NAME",
        help=(
            "A diff effect verified in the diff body. Known values: "
            + ", ".join(sorted(_EFFECT_TABLE))
            + ". An unknown value fails closed."
        ),
    )
    parser.add_argument(
        "--pin",
        action="append",
        default=[],
        metavar="AXIS",
        help="A caller-pinned always-on axis, canonical or local. Repeatable.",
    )
    parser.add_argument(
        "--deep",
        action="store_true",
        help=(
            "Deep review: select every canonical axis regardless of risk, and "
            "each local axis whose scanner reads a changed file."
        ),
    )
    parser.add_argument(
        "--references-dir",
        type=Path,
        default=None,
        help="Directory holding the canonical axis prompts (references/*.md).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    references_dir = args.references_dir or _default_references_dir()
    if not references_dir.is_dir():
        print(
            f"select_axes: references directory not found: {references_dir}",
            file=sys.stderr,
        )
        return 2

    candidates = discover_canonical_axes(references_dir)
    if not candidates:
        print(
            f"select_axes: no canonical axis prompts in {references_dir}",
            file=sys.stderr,
        )
        return 2

    known = set(candidates) | set(LOCAL_AXES)
    unknown_pins = [axis for axis in args.pin if axis not in known]
    if unknown_pins:
        print(
            "select_axes: unknown pinned axis: "
            + ", ".join(sorted(unknown_pins))
            + ". Expected one of: "
            + ", ".join(sorted(known)),
            file=sys.stderr,
        )
        return 2

    result = select_axes(
        changed_paths=args.changed_path,
        canonical_candidates=candidates,
        effects=args.effect,
        pinned=args.pin,
        deep=args.deep,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
