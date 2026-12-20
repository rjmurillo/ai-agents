"""Read historical source for replay without giving the reviewer a live checkout.

Use a local shallow fetch, not a linked checkout that shares the source's refs,
objects and reflogs. Read regular blobs through the detached index. Never run
a checkout filter, follow a symlink, or execute code from the change.
"""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path
from typing import Any

import replay_mine as mine

HISTORICAL = "worktree_at_introducer"
CONTEXTS = ("diff_only", HISTORICAL)
MAX_SOURCE_CHARS = 24_000
MAX_BLOB_BYTES = 1_000_000


def prompt_digest(prompt: dict[str, Any]) -> str:
    """Bind the two messages, independent of the label on the control arm."""
    return mine.digest(json.dumps([prompt["system"], prompt["user"]], separators=(",", ":")))


def verify_checkout(source: Path, checkout: Path, sha: str) -> None:
    """Only a detached checkout containing the exact introduction may supply context."""
    if (
        checkout.resolve() == source.resolve()
        or mine.repo_root(checkout) != checkout.resolve()
        or mine.run_git(checkout, "symbolic-ref", "-q", "HEAD").returncode != 1
        or mine.git(checkout, "rev-parse", "HEAD").strip() != sha
        or mine.git(checkout, "rev-list", "--all").splitlines() != [sha]
    ):
        raise mine.ConfigError("historical replay needs an isolated detached introducer")


def _snapshot(source: Path, checkout: Path, sha: str) -> None:
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise mine.ConfigError("expected a full introducer SHA")
    # An empty template prevents inherited hooks and object alternates.
    mine.git(checkout, "init", "-q", "--template=")
    mine.git(
        checkout,
        "-c",
        "protocol.allow=never",
        "-c",
        "protocol.file.allow=always",
        "-c",
        "fetch.fsckObjects=true",
        "fetch",
        "--quiet",
        "--no-tags",
        "--depth=1",
        "--no-write-fetch-head",
        "--no-recurse-submodules",
        source.resolve().as_uri(),
        sha,
    )
    mine.git(checkout, "update-ref", "--no-deref", "HEAD", sha)
    verify_checkout(source, checkout, sha)
    mine.git(checkout, "read-tree", sha)


def _excerpts(checkout: Path, files: list[str]) -> str:
    entries = mine.git(checkout, "ls-files", "--stage", "-z", "--", *files)
    chunks: list[str] = []
    remaining = MAX_SOURCE_CHARS
    for entry in entries.rstrip("\0").split("\0"):
        if not entry or remaining <= 0:
            break
        meta, path = entry.split("\t", 1)
        mode, oid, _ = meta.split()
        if path not in files or mode not in ("100644", "100755"):
            continue
        if int(mine.git(checkout, "cat-file", "-s", oid)) > MAX_BLOB_BYTES:
            continue
        text = mine.git(checkout, "cat-file", "blob", oid)
        if not text.strip() or "\0" in text:
            continue
        limit = min(remaining, max(1_000, MAX_SOURCE_CHARS // len(files)))
        chunks.append(f"File {path} at introduction (prefix):\n{text[:limit]}")
        remaining -= min(len(text), limit)
    if not chunks:
        raise mine.ConfigError("no reviewable source at the introducer for historical replay")
    return "\n\n".join(chunks)


def source_context(repo: Path, introducer: dict[str, Any]) -> str:
    """Select files from the introduction only. No later fix is an input."""
    files = introducer["files_reviewed"]
    if not files:
        raise mine.ConfigError("no files for historical replay")
    try:
        with tempfile.TemporaryDirectory(prefix="replay-", dir=repo.resolve().parent) as name:
            checkout = Path(name)
            _snapshot(repo, checkout, introducer["sha"])
            return _excerpts(checkout, files)
    except OSError as exc:
        raise mine.GitError(f"cannot prepare historical replay beside {repo}: {exc}") from exc


def verify_rows(
    rows: list[dict[str, Any]], expected: dict[tuple[str, str], str], reference: str
) -> None:
    """Each row must identify the same reviewer model and its exact input messages."""
    model = None
    served = None
    for row in rows:
        arm = reference if row["condition"] == "null_control" else row["condition"]
        key = row["case_id"], arm
        if key not in expected or row.get("prompt_sha256") != expected[key]:
            raise mine.ConfigError(f"{key}: historical prompt digest mismatch")
        value = row.get("model")
        if not isinstance(value, str) or not value.strip() or (model and model != value):
            raise mine.ConfigError("aggregate replay requires one reviewer model for every row")
        actual = row.get("served_model", value)
        if served is not None and served != actual:
            raise mine.ConfigError("aggregate replay requires one served model for every row")
        served = actual
        model = value
