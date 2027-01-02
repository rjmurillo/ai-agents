#!/usr/bin/env python3
"""orphan-ref-validator skill catalog enumeration.

Enumerates the live skill catalog at ``.claude/skills/<name>/SKILL.md`` so
``scan`` can decide whether a backticked kebab reference resolves to a real
skill. A subdirectory without a ``SKILL.md`` is a partial or in-progress
skill that cannot legally be referenced, so it is excluded.

Also enumerates the *sibling* artifact namespaces (agents, slash commands,
review axes, Serena memories). ``SKILL_REF_RE`` matches any backticked
kebab-case token, so a prose mention of an artifact that is not a skill
(the ``high-level-advisor`` agent, the ``decision-rigor`` review axis, the
``testing-002-test-first-development`` memory) is indistinguishable from a
reference to a deleted skill. Resolving against these namespaces is what
separates "names a real thing that is not a skill" from "names nothing".

Accepted trade-off: when a skill is deleted and its name also exists in a
sibling namespace, a *bare* mention of the name no longer flags. Measured on
2026-07-26, 7 of 96 skills share a name with a sibling (``merge-resolver``,
``negotiation``, ``pr-comment-responder`` and ``retrospective`` shipped as both
a skill and an agent; ``negotiation`` left both trees on 2026-12-01 and
``pr-comment-responder`` is skill-only since 2026-11-09; ``observability`` is
also a review axis; ``chestertons-fence`` and ``threat-modeling`` also name
memories). A bare
mention still resolves to a live artifact, so passing it is correct. Prose
that explicitly calls the token a skill is held to REQ-009 AC-2 and resolves
against the catalog alone, so the deletion is still caught. ``test_scan.py``
pins both halves.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import NamedTuple

LOGGER = logging.getLogger("orphan_ref_validator")

# This skill's own directory name. Its presence in a scanned repository's
# catalog means that repository owns the skills, so its catalog is complete.
_THIS_SKILL = "orphan-ref-validator"
# The toolkit's own repository caps a Hermes pack's file count, so on Hermes the toolkit
# installs as sibling directories with this prefix, each with its own ``skills/``.
_PACK_PREFIX = "project-toolkit-"


class SkillCatalog(NamedTuple):
    """Every name a skill reference in one repository may resolve to.

    ``local`` is ``None`` when the repository has no catalog directory.
    ``plugin`` maps installed plugin skills to their directories. It is
    ``None`` when the repository's own catalog is the only authority.
    """

    repo_root: Path
    local: set[str] | None
    siblings: frozenset[str] = frozenset()
    plugin: dict[str, Path] | None = None


# Directories whose ``*.md`` stems are legal, non-skill reference targets.
# Each entry is a (relative directory, recursive) pair.
_SIBLING_FILE_NAMESPACES: tuple[tuple[tuple[str, ...], bool], ...] = (
    ((".claude", "agents"), False),
    ((".claude", "commands"), False),
    ((".serena", "memories"), True),
)

# Reference documents bundled inside a skill (``.claude/skills/<skill>/
# references/<name>.md``). The review axes live here and are cited by bare
# name throughout the specs.
_SKILL_REFERENCE_DIR = "references"


def skills_dir(repo_root: Path) -> Path:
    """Return the skill catalog directory inside ``repo_root``.

    Single source of truth for the local catalog location. ``repo_root`` is
    the scanned repository (the consumer's cwd), never this script's own
    install root, so the path stays correct in a vendored plugin. The catalog
    beside this script is ``enumerate_plugin_skills``.
    """
    return repo_root / ".claude" / "skills"


def enumerate_skills(repo_root: Path) -> set[str] | None:
    """Return the set of skill names found at ``.claude/skills/<name>/SKILL.md``.

    Returns ``None`` when ``.claude/skills/`` is absent or is not a
    directory so callers can distinguish "no directory" (undeterminable)
    from "directory with zero skills" (deterministic count of zero).
    """
    return _catalog_names(skills_dir(repo_root))


def _catalog_names(catalog: Path) -> set[str] | None:
    if not catalog.is_dir():
        return None
    return {d.name for d in catalog.iterdir() if d.is_dir() and (d / "SKILL.md").exists()}


def enumerate_plugin_skills(
    repo_root: Path, script: Path = Path(__file__)
) -> dict[str, Path] | None:
    """Map each installed toolkit skill to its directory, for a consumer repository.

    A consumer names installed plugin skills in its own documents without
    copying them into its checkout (issue #8069). The catalog is found from
    this file's location because a direct ``python scan.py`` run has no
    plugin-root environment variable. On a host that splits the toolkit into
    packs, every installed pack counts. A skill the repository also holds is
    left out: the local one wins.

    Returns:
        Skill directories by name, or ``None`` when the installed catalog must
        not be used. That is when this script does not sit in a skill, or when
        ``repo_root`` holds this skill itself. Such a repository owns or
        vendors the skills, so a stale plugin cache must not hide a skill it
        deleted.
    """
    local = enumerate_skills(repo_root) or set()
    skill = script.resolve().parents[1]
    if _THIS_SKILL in local or not (skill / "SKILL.md").exists():
        return None
    catalogs = [skill.parent]
    pack = skill.parents[1]
    if pack.name.startswith(_PACK_PREFIX):
        catalogs += [p / "skills" for p in pack.parent.glob(f"{_PACK_PREFIX}*") if p != pack]
    found: dict[str, Path] = {}
    for catalog in catalogs:
        try:
            names = _catalog_names(catalog)
        except OSError as exc:
            LOGGER.warning("could not read installed skills at %s: %s", catalog, exc)
            continue
        if names:
            found.update((name, catalog / name) for name in names - local)
    return found


def enumerate_sibling_artifacts(repo_root: Path) -> frozenset[str]:
    """Return names of non-skill artifacts a backticked token may legally name.

    Covers agents, slash commands, Serena memories, and skill-bundled
    reference documents (the review axes). A token that resolves here names a
    real artifact in this repository, so it is a valid reference and not an
    orphaned skill reference.

    Returns an empty set when none of the namespaces exist (a vendored
    install), which leaves the caller's behavior unchanged.
    """
    names: set[str] = set()
    for parts, recursive in _SIBLING_FILE_NAMESPACES:
        directory = repo_root.joinpath(*parts)
        if not directory.is_dir():
            continue
        globber = directory.rglob if recursive else directory.glob
        names.update(p.stem for p in globber("*.md") if p.is_file())

    catalog = skills_dir(repo_root)
    if catalog.is_dir():
        for skill_dir in catalog.iterdir():
            references = skill_dir / _SKILL_REFERENCE_DIR
            if not references.is_dir():
                continue
            names.update(p.stem for p in references.glob("*.md") if p.is_file())

    return frozenset(names)
