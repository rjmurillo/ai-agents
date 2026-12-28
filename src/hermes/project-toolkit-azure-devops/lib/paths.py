"""Vendor-portable path resolution for skill scripts (Issue #2050).

Skills that ship in a vendored plugin install (Copilot CLI and similar
harnesses) cannot assume the consumer repo has a `.claude/` directory or
the upstream `.agents/` tree. This module centralizes the two resolution
policies every skill needs so no script hard-codes an upstream-only path.

Two policies:

- `resolve_skill_resource(skill, relpath)` is the READ path. It locates a
  file that ships inside the plugin (a reference doc, a helper script). This
  helper uses this local candidate order:
    1. `${COPILOT_PLUGIN_ROOT}/skills/<skill>/<relpath>` or
       `${CLAUDE_PLUGIN_ROOT}/skills/<skill>/<relpath>` when set by the harness.
    2. `.claude/skills/<skill>/<relpath>` resolved from the current working
       directory (Claude Code project layout).
    3. `skills/<skill>/<relpath>` resolved relative to the plugin install
       root discovered by walking up from this file to the
       `.claude-plugin/plugin.json` marker, a `.claude` directory, or a
       directory holding `skills/` beside `lib/paths.py` (vendored install,
       including the Codex, Cursor and Muse trees).
  Returns the first candidate that exists, else None. Read-only: it never
  creates anything.

- `resolve_artifact_root(subdir, base=None)` is the WRITE path. Skills write
  artifacts to a consumer-side location, defaulting to
  `<cwd>/.project-toolkit/<subdir>`.
  The directory is created lazily (parents=True, exist_ok=True). A caller that
  already knows the repository root (for example a session script that resolved
  it from git) passes it as `base` so the artifact anchors at
  `<base>/.project-toolkit/<subdir>` instead of the current working directory. The root
  is overridable by the `AI_AGENTS_ARTIFACT_ROOT` environment variable so a
  consumer can redirect every skill's output to one place; the override wins
  over both `base` and the cwd default.

- `artifact_dir(subdir, base=None)` applies the identical resolution rule but
  creates nothing. A caller that only reads (probing for a prior artifact,
  reporting where output would land) uses this so a read never materializes an
  empty directory on the consumer's disk.

Relationship to existing skills:
  The read path uses a three-location fallback like `/review`, but the
  environment variable and concrete resource paths are local to this helper.
  `/review` documents `CLAUDE_SKILL_DIR` for its first candidate. This helper
  uses `COPILOT_PLUGIN_ROOT` or `CLAUDE_PLUGIN_ROOT` because packaged plugin
  installs expose the plugin root, not one skill directory. The write path is
  new (the `/review` skill has no write artifact), modeled on `/spec` Step 0 writing
  `.project-toolkit/metrics/STEP-0-METRICS.md` lazily under the consumer cwd. The
  AI_AGENTS_ARTIFACT_ROOT override is added so the consumer, not the skill,
  owns the artifact location.

Related sources: `.claude/skills/review/SKILL.md`, section "Path resolution
(harness-agnostic)". Plugin-root marker reuse:
`.claude/lib/bootstrap.py::resolve_plugin_lib_dir` (COPILOT_PLUGIN_ROOT, then
CLAUDE_PLUGIN_ROOT, then the `.claude-plugin/plugin.json` walk-up). This file
is a sibling write-path resolver to that read-path resolver per the Issue #2050
batch decision.
"""

from __future__ import annotations

import os
from pathlib import Path, PureWindowsPath

_PLUGIN_MARKER = Path(".claude-plugin") / "plugin.json"


def _plugin_root_env() -> str | None:
    """Return the harness-provided plugin root, if any."""
    return os.environ.get("COPILOT_PLUGIN_ROOT") or os.environ.get("CLAUDE_PLUGIN_ROOT")


def _ships_skills_beside_lib(directory: Path) -> bool:
    """Return True when ``directory`` holds ``skills/`` and this file under ``lib/``."""
    return (directory / "skills").is_dir() and (directory / "lib" / "paths.py").is_file()


def _plugin_install_root() -> Path | None:
    """Return the marker-discovered plugin install root, or None.

    A directory carrying ``_PLUGIN_MARKER`` is a root. So is one literally
    named ``.claude``, even without that marker: ADR-109 B6 deleted
    ``.claude/.claude-plugin/plugin.json`` (it is now the binplaced dogfood
    copy of ``src/claude/``, not an independent marketplace source), but this
    file lives under ``.claude/`` in every real checkout, so the first
    ``.claude``-named ancestor found walking up from here is unambiguously
    this file's own plugin root.

    The Codex, Cursor and Muse trees carry byte copies of this file but not
    the Claude marker or a ``.claude`` directory. A directory that holds both
    ``skills/`` and ``lib/paths.py`` is their root: every harness tree ships
    its skills and lib side by side.
    """
    cur = Path(__file__).resolve().parent
    while True:
        if (
            (cur / _PLUGIN_MARKER).is_file()
            or cur.name == ".claude"
            or _ships_skills_beside_lib(cur)
        ):
            return cur
        if cur.parent == cur:
            return None
        cur = cur.parent


def _normalize_relpath(relpath: str | Path) -> Path:
    """Reject NUL bytes, anchored paths and parent-escapes in a relative path.

    A skill resource path is always relative to the skill directory. An
    anchored path or a `..` segment is a caller bug and a traversal risk,
    so raise rather than resolve it.

    Every test uses Windows rules on every host. There, joining a path that
    has a drive (`C:foo`) or a root (`\\foo`) can discard the base, yet
    `is_absolute()` is False for both. Python before 3.12 also parses each
    joined component again, so a later drive (`logs/D:foo`) does the same. A
    POSIX absolute path has a root under these rules.
    """
    raw = os.fspath(relpath)
    if "\0" in raw:
        raise ValueError(f"relpath must not contain a NUL byte: {relpath!r}")
    rel = Path(raw)
    if str(rel) == ".":
        raise ValueError(f"relpath must not be empty or '.': {relpath!r}")
    win = PureWindowsPath(raw)
    if win.anchor or any(PureWindowsPath(part).drive for part in win.parts):
        raise ValueError(f"relpath must be relative, got a drive or root: {relpath!r}")
    if ".." in win.parts:
        raise ValueError(f"relpath must not contain '..': {relpath!r}")
    return rel


def _normalize_skill_name(skill: str) -> str:
    """Reject skill names that escape the skills directory."""
    name = skill.strip()
    if not name:
        raise ValueError("skill must be a non-empty name")
    rel = _normalize_relpath(name)
    if len(rel.parts) != 1:
        raise ValueError("skill must be a single directory name")
    return rel.as_posix()


def resolve_skill_resource(skill: str, relpath: str | Path) -> Path | None:
    """Resolve a read-only resource shipped inside a skill.

    Tries each candidate in order and returns the first that exists:
      1. `${COPILOT_PLUGIN_ROOT}/skills/<skill>/<relpath>` or
         `${CLAUDE_PLUGIN_ROOT}/skills/<skill>/<relpath>`
      2. `<cwd>/.claude/skills/<skill>/<relpath>`
      3. `<plugin install root>/skills/<skill>/<relpath>`

    Args:
        skill: Skill directory name (for example "review").
        relpath: Path of the resource within the skill directory, relative
            (for example "references/analyst.md"). Must not have a drive or
            root, or contain a `..` segment or a NUL byte.

    Returns:
        The resolved absolute Path of the first existing candidate, or None
        when no candidate exists.

    Raises:
        ValueError: When skill is empty, or when skill or relpath has a drive
            or root, escapes its parent with `..`, or contains a NUL byte.
    """
    skill_name = _normalize_skill_name(skill)
    rel = _normalize_relpath(relpath)

    candidates: list[Path] = []

    plugin_env = _plugin_root_env()
    if plugin_env:
        candidates.append(Path(plugin_env).resolve() / "skills" / skill_name / rel)

    candidates.append(Path.cwd() / ".claude" / "skills" / skill_name / rel)

    install_root = _plugin_install_root()
    if install_root is not None:
        candidates.append(install_root / "skills" / skill_name / rel)

    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()

    return None


def artifact_dir(subdir: str | Path, base: str | Path | None = None) -> Path:
    """Resolve a skill artifact directory without creating it.

    Applies the same resolution rule as `resolve_artifact_root` (the
    `AI_AGENTS_ARTIFACT_ROOT` override, then `base`, then the cwd default) but
    performs no filesystem mutation. A read path that only needs to know where
    an artifact would live calls this, so probing for a prior artifact never
    leaves an empty directory behind.

    Args:
        subdir: Artifact subdirectory under the artifact root (for example
            "analysis" or "metrics"). Must not have a drive or
            root, escape the artifact root with `..`, or contain a NUL byte.
        base: Optional base directory whose `.project-toolkit` subdirectory anchors the
            artifact root. Defaults to the current working directory. The
            `AI_AGENTS_ARTIFACT_ROOT` override, when set, takes precedence.

    Returns:
        The resolved absolute Path of `<root>/<subdir>`, which may not exist.

    Raises:
        ValueError: When subdir is empty, has a drive or root, or contains
            `..` or a NUL byte, or when `base` is given and is not an existing
            directory.
    """
    if not str(subdir).strip():
        raise ValueError("subdir must be non-empty")
    sub = _normalize_relpath(subdir)

    override = os.environ.get("AI_AGENTS_ARTIFACT_ROOT")
    if override and override.strip():
        root = Path(override).expanduser().resolve()
    elif base is not None:
        base_root = Path(base).expanduser().resolve()
        if not base_root.is_dir():
            raise ValueError(f"base must be an existing directory: {base_root}")
        root = base_root / ".project-toolkit"
    else:
        root = Path.cwd().resolve() / ".project-toolkit"

    return (root / sub).resolve()


def resolve_artifact_root(subdir: str | Path, base: str | Path | None = None) -> Path:
    """Resolve and create the write directory for a skill artifact.

    The default root is `<cwd>/.project-toolkit`. A caller that already knows the
    repository root passes it as `base` so the root becomes
    `<base>/.project-toolkit`.
    Both are overridden by the `AI_AGENTS_ARTIFACT_ROOT` environment variable,
    which a consumer sets to redirect every skill's output to one place. The
    returned directory (`<root>/<subdir>`) is created lazily with parents.

    Callers that only read use `artifact_dir`, which applies the same rule
    without creating anything.

    Args:
        subdir: Artifact subdirectory under the artifact root (for example
            "analysis" or "metrics"). Must not have a drive or
            root, escape the artifact root with `..`, or contain a NUL byte.
        base: Optional base directory whose `.project-toolkit` subdirectory anchors the
            artifact root. Defaults to the current working directory. The
            `AI_AGENTS_ARTIFACT_ROOT` override, when set, takes precedence.

    Returns:
        The resolved absolute Path of the created `<root>/<subdir>`.

    Raises:
        ValueError: When subdir is empty, has a drive or root, or contains
            `..` or a NUL byte, or when `base` is given and is not an existing
            directory.
        OSError: When the directory cannot be created.
    """
    target = artifact_dir(subdir, base)
    target.mkdir(parents=True, exist_ok=True)
    return target
