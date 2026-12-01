"""Hash the plugin tree and one agent file at one git ref, for the agent evidence check.

The rows and digests here are the ones ``_skillopt_agent_surface`` writes in the working tree
(ADR-057 Amendment 2026-12-01 item 3). ``test_the_surface_hash_matches_the_writer`` and
``test_the_tree_hash_matches_the_writer`` in ``tests/validation/test_agent_rewrite_gate.py``
fail when they differ.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING

from skill_rewrite_blobs import regular_files, sha256_of_files
from skill_rewrite_skills import Git, SkillSide

if TYPE_CHECKING:
    from skill_rewrite_context import Context

PLUGIN_DIR = "src/claude"
AGENT_DIR = f"{PLUGIN_DIR}/agents"


def plugin_rows(git: Git, ref: str, plugin_dir: str = PLUGIN_DIR) -> list[list[str]]:
    """Sorted ``[path relative to plugin_dir, file sha256]`` rows of the regular files at *ref*.

    The plugin tree the runner stages is ``src/claude``. This is the row set that
    ``_skillopt_evidence_receipt.agent_tree_sha256`` hashes in the working tree.

    Returns:
        The rows, sorted by path.
    """
    prefix = f"{plugin_dir}/"
    files = regular_files(git, ref, prefix)
    shas = sha256_of_files(git, ref, files)
    return sorted([path[len(prefix) :], shas[path]] for path in files)


def rows_digest(rows: list[list[str]]) -> str:
    """Hash rows as the receipt writer does: canonical JSON over the sorted rows.

    The conformance tests ``test_the_surface_hash_matches_the_writer`` and
    ``test_the_tree_hash_matches_the_writer`` in ``tests/validation/test_agent_rewrite_gate.py``
    fail when this digest and the writer's digest differ.

    Returns:
        The SHA-256 hex digest.
    """
    text = json.dumps(sorted(rows), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_agent(git: Git, ref: str, name: str) -> SkillSide:
    """Read one agent at one ref. Only the existence of ``src/claude/agents/<name>.md`` matters.

    Returns:
        A side whose ``skill_md_path`` is the agent file, or None when it is absent.
    """
    path = f"{AGENT_DIR}/{name}.md"
    return SkillSide(skill_md_path=path if path in git.files(ref, path) else None)


def agent_prompt_surface_sha256(git: Git, ref: str, name: str) -> str:
    """Hash the one row ``[["<name>.md", sha256]]``, as the receipt writer hashes the file.

    Conformance test: ``test_the_surface_hash_matches_the_writer``.

    Returns:
        The SHA-256 hex digest of that row.
    """
    path = f"{AGENT_DIR}/{name}.md"
    return rows_digest([[f"{name}.md", hashlib.sha256(git.blob(ref, path)).hexdigest()]])


def agent_tree_sha256(rows: list[list[str]], name: str) -> str:
    """Hash the plugin tree *rows* (from :func:`plugin_rows`) except ``agents/<name>.md``.

    Conformance test: ``test_the_tree_hash_matches_the_writer``.

    Returns:
        The SHA-256 hex digest of the rows that are left.
    """
    skipped = f"agents/{name}.md"
    return rows_digest([row for row in rows if row[0] != skipped])


def rows_at(ctx: Context, ref: str) -> list[list[str]]:
    """Read the plugin tree at *ref* once per ref, with one subprocess for all blobs.

    Returns:
        The ``[path, sha256]`` rows of that tree.
    """
    if ref not in ctx.rows:
        ctx.rows[ref] = plugin_rows(ctx.git, ref)
    rows: list[list[str]] = ctx.rows[ref]
    return rows
