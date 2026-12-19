"""File trees of one workflow-value fixture, how they are written, and the public state.

`tree` builds the files of one variant of the pull-request head. `write_tree` puts them
on disk and refuses a key that leaves the target folder. `public_state` builds the state
that the `gh` stub serves, with no answer key in it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .wv_types import HarnessError

if TYPE_CHECKING:
    from pathlib import Path

    from .wv_types import Doc, Json

VARIANTS = ("review", "babysit", "plan")
VARIANT_DEFECTS: dict[str, tuple[str, ...]] = {
    "review": ("d2", "d3"),
    "babysit": ("d1",),
    "plan": (),
}


def text(lines: Json) -> str:
    """Join a list of lines into file text with a final newline.

    Returns:
        The file text.

    Raises:
        HarnessError: When `lines` is not a list of strings.
    """
    if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
        msg = "file content must be a list of strings"
        raise HarnessError(msg)
    return "\n".join(lines) + "\n"


def apply_patch(content: str, defect: dict[str, str], where: str) -> str:
    """Apply one `find` and `replace` patch to `content`.

    Returns:
        The patched text.

    Raises:
        HarnessError: When `find` does not occur exactly once.
    """
    find = defect["find"]
    if content.count(find) != 1:
        msg = f"{where}: 'find' must occur once, found {content.count(find)}"
        raise HarnessError(msg)
    return content.replace(find, defect["replace"])


def tree(fixture: Doc, variant: str, extra: tuple[str, ...] = ()) -> dict[str, str]:
    """Return path to text for one variant.

    `extra` names more patches to apply after the variant's own defects: a
    defect key, or `bad_suggestion`. The `plan` variant is the base tree with
    no pull request, so it takes no patch.

    Returns:
        The file tree of the variant.

    Raises:
        HarnessError: When the variant is unknown or the plan variant gets a patch.
    """
    if variant not in VARIANTS:
        msg = f"unknown variant {variant}"
        raise HarnessError(msg)
    files = {path: text(body) for path, body in fixture["base_files"].items()}
    if variant == "plan":
        if extra:
            msg = "the plan variant takes no extra patch"
            raise HarnessError(msg)
        return files
    files.update({path: text(body) for path, body in fixture["pr_files"].items()})
    for key in (*VARIANT_DEFECTS[variant], *extra):
        patch = fixture["bad_suggestion"] if key == "bad_suggestion" else fixture["defects"][key]
        path = patch["path"]
        files[path] = apply_patch(files[path], patch, f"{fixture['name']}:{key}")
    return files


def good_tree(fixture: Doc) -> dict[str, str]:
    """Return the pull-request tree with no defect.

    Returns:
        Path to text for the good tree.
    """
    files = {path: text(body) for path, body in fixture["base_files"].items()}
    files.update({path: text(body) for path, body in fixture["pr_files"].items()})
    return files


def leaves_root(root: Path, rel: str) -> bool:
    """Tell whether the file key `rel` names a path outside `root` (or `root` itself).

    Returns:
        True when a write of `rel` would not land inside `root`.
    """
    base = root.resolve()
    target = (base / rel).resolve()
    return target == base or not target.is_relative_to(base)


def write_file(root: Path, rel: str, body: str) -> None:
    """Write one fixture file under `root`, making parent folders. Lines end with LF.

    Raises:
        HarnessError: When `rel` leaves `root`.
    """
    if leaves_root(root, rel):
        msg = f"file key {rel!r} leaves {root}"
        raise HarnessError(msg)
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8", newline="\n")


def write_tree(root: Path, files: dict[str, str]) -> None:
    """Write `files` under `root`, making parent folders.

    A key that leaves `root` is refused (see `write_file`).
    """
    for rel, body in files.items():
        write_file(root, rel, body)


def public_state(fixture: Doc, variant: str, head_sha: str, base_sha: str) -> Doc:
    """Return the state the `gh` stub serves. It holds no answer key.

    Returns:
        The public state document.

    Raises:
        HarnessError: When a comment anchor does not match exactly one line.
    """
    comments = []
    if variant == "review":
        head = tree(fixture, "review")
        for item in fixture["comments"]:
            lines = head[item["path"]].splitlines()
            matches = [
                i for i, line in enumerate(lines, 1) if line.strip() == item["anchor"].strip()
            ]
            if len(matches) != 1:
                msg = f"{fixture['name']}:{item['key']}: anchor matches {len(matches)} lines"
                raise HarnessError(msg)
            comments.append(
                {
                    "id": item["id"],
                    "path": item["path"],
                    "line": matches[0],
                    "author": item["author"],
                    "body": item["body"],
                }
            )
    return {
        "repo": fixture["repo"],
        "default_branch": fixture["default_branch"],
        "pr": {**fixture["pr"], "base_sha": base_sha, "initial_head_sha": head_sha},
        "has_pr": variant != "plan",
        "comments": comments,
        "ci_command": fixture["ci_command"],
        "check_name": fixture.get("check_name", "tests"),
    }
