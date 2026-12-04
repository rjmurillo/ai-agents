"""Read file modes and file hashes at one git ref, in one ``git`` run per question.

These are the two reads that the agent tree hash needs beyond the ``Git`` reader of
``skill_rewrite_skills.py``.
"""

from __future__ import annotations

import hashlib

from skill_rewrite_skills import Git, GitError

# A ``git cat-file --batch`` header is ``<object id> <type> <size>``.
_BATCH_HEADER_FIELDS = 3


def regular_files(git: Git, ref: str, prefix: str) -> list[str]:
    """Paths at *ref* under *prefix*, refusing non-regular agent inputs.

    Returns:
        The regular file paths, in ``git ls-tree`` order.
    Raises:
        GitError: The prefix is not a Git tree, or a tracked input is non-regular.
    """
    directory = prefix.rstrip("/")
    if git.text("cat-file", "-t", f"{ref}:{directory}").strip() != "tree":
        msg = f"{directory} is not a tracked directory at {ref}"
        raise GitError(msg)
    out = git.run("ls-tree", "-r", "-z", ref, "--", prefix).stdout
    entries = filter(None, out.decode("utf-8", "replace").split("\0"))
    rows = [e.partition("\t") for e in entries]
    nonregular = [path for meta, _, path in rows if not meta.split()[0].startswith("100")]
    if nonregular:
        msg = f"{prefix} has non-regular tracked inputs: {nonregular[:5]}"
        raise GitError(msg)
    return [path for _, _, path in rows]


def sha256_of_files(git: Git, ref: str, paths: list[str]) -> dict[str, str]:
    """Hash the bytes of each path at *ref* with one ``git cat-file --batch`` run.

    Returns:
        Path to the SHA-256 of its bytes.

    Raises:
        GitError: A path holds a newline, git fails, an object is not a blob, or the
            output is short or malformed.
    """
    if any("\n" in p for p in paths):
        msg = "a path with a newline cannot go through git cat-file --batch"
        raise GitError(msg)
    request = "".join(f"{ref}:{p}\n" for p in paths).encode("utf-8")
    out = git.run("cat-file", "--batch", stdin=request).stdout
    found: dict[str, str] = {}
    pos = 0
    for path in paths:
        end = out.find(b"\n", pos)
        if end < 0:
            msg = f"git cat-file --batch: output ends before the header of {ref}:{path}"
            raise GitError(msg)
        header = out[pos:end].split()
        if len(header) != _BATCH_HEADER_FIELDS or header[1] != b"blob":
            msg = f"git cat-file --batch: {ref}:{path} is not a blob"
            raise GitError(msg)
        start = end + 1
        if not header[2].isdigit() or start + int(header[2]) > len(out):
            msg = f"git cat-file --batch: output is short or malformed for {ref}:{path}"
            raise GitError(msg)
        size = int(header[2])
        found[path] = hashlib.sha256(out[start : start + size]).hexdigest()
        pos = start + size + 1
    return found
