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

import replay_mine as mine

PROVENANCE = ("model", "served_model", "prompt_sha256")

HISTORICAL = "worktree_at_introducer"
CONTEXTS = ("diff_only", HISTORICAL)
MAX_SOURCE_CHARS = 24_000
MAX_BLOB_BYTES = 1_000_000


def prompt_digest(prompt: mine.Payload) -> str:
    # Labels can differ between identical control prompts.
    messages = json.dumps([prompt["system"], prompt["user"]], separators=(",", ":"))
    digest: str = mine.digest(messages)
    return digest


def verify_checkout(source: Path, checkout: Path, sha: str) -> None:
    """Restrict context to the exact introduction.

    Raises:
        ConfigError: The checkout is shared, attached or contains other revisions.
    """
    if (
        checkout.resolve() == source.resolve()
        or mine.repo_root(checkout) != checkout.resolve()
        or mine.run_git(checkout, "symbolic-ref", "-q", "HEAD").returncode != 1
        or mine.git(checkout, "rev-parse", "HEAD").strip() != sha
        or mine.git(checkout, "rev-list", "--all").splitlines() != [sha]
    ):
        message = "historical replay needs an isolated detached introducer"
        raise mine.ConfigError(message)


def _snapshot(source: Path, checkout: Path, sha: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        message = "expected a full introducer SHA"
        raise mine.ConfigError(message)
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
        if (
            path not in files
            or mode not in {"100644", "100755"}
            or int(mine.git(checkout, "cat-file", "-s", oid)) > MAX_BLOB_BYTES
        ):
            continue
        text = mine.git(checkout, "cat-file", "blob", oid)
        if not text.strip() or "\0" in text:
            continue
        limit = min(remaining, max(1_000, MAX_SOURCE_CHARS // len(files)))
        chunks.append(f"File {path} at introduction (prefix):\n{text[:limit]}")
        remaining -= min(len(text), limit)
    if not chunks:
        message = "no reviewable source at the introducer for historical replay"
        raise mine.ConfigError(message)
    return "\n\n".join(chunks)


def source_context(repo: Path, introducer: mine.Payload) -> str:
    """Select files from the introduction only. No later fix is an input.

    Returns:
        Source excerpts from the detached index.

    Raises:
        ConfigError: The introduction has no reviewable files.
        GitError: Preparing or reading the snapshot failed.
    """
    files = introducer["files_reviewed"]
    if not files:
        message = "no files for historical replay"
        raise mine.ConfigError(message)
    try:
        root = Path(tempfile.gettempdir()).resolve()
        parent = repo.resolve().parent if root.is_relative_to(repo.resolve()) else root
        with tempfile.TemporaryDirectory(prefix="replay-", dir=parent) as name:
            checkout = Path(name)
            _snapshot(repo, checkout, introducer["sha"])
            return _excerpts(checkout, files)
    except OSError as exc:
        message = f"cannot prepare historical replay for {repo}: {exc}"
        raise mine.GitError(message) from exc


def check_identity(rows: list[mine.Payload], what: str, *, strict: bool) -> None:
    """Check that every row names one reviewer model and one served model.

    Rows are checked when `strict` is set or any row carries a provenance field.
    Deterministic rows carry none, so they name no identity to contradict.
    A row without `served_model` (an error row) counts as `model` when `strict`
    and is not compared otherwise.

    Raises:
        ConfigError: A row has no usable model, or the rows name more than one.
    """
    model = None
    served = None
    if not strict and not any(key in row for row in rows for key in PROVENANCE):
        return
    for row in rows:
        value = row.get("model")
        if not isinstance(value, str) or not value.strip() or (model and model != value):
            message = f"{what} requires one reviewer model for every row"
            raise mine.ConfigError(message)
        actual = row.get("served_model", value if strict else served)
        if served is not None and served != actual:
            message = f"{what} requires one served model for every row"
            raise mine.ConfigError(message)
        served = actual
        model = value


def verify_rows(
    rows: list[mine.Payload], expected: dict[tuple[str, str], str], reference: str
) -> None:
    """Check reviewer identity and input messages.

    Raises:
        ConfigError: Any row changed the model or historical prompt.
    """
    for row in rows:
        arm = reference if row["condition"] == "null_control" else row["condition"]
        key = row["case_id"], arm
        if key not in expected or row.get("prompt_sha256") != expected[key]:
            message = f"{key}: historical prompt digest mismatch"
            raise mine.ConfigError(message)
    check_identity(rows, "aggregate replay", strict=True)
