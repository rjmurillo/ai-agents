"""Write an opt-in lean copy of the Claude Code plugin as a local marketplace.

The full `project-toolkit` plugin lists every skill name and description to
the model on each request. The lean copy sets `disable-model-invocation: true`
in the frontmatter of every `SKILL.md`. Claude Code then leaves the skills out
of the model's listing, so each request is smaller. Every skill stays in the
copy and the user can still start it with `/project-toolkit:<skill>`. Agents
and the plugin name do not change. In the hook files, the reinstall hint
`/plugin install project-toolkit@ai-agents` points to the lean marketplace.

The cost: Claude Code refuses every `Skill` tool call for a toolkit skill. A
step in a skill or agent prompt that starts another skill gets that refusal,
so the user must start that skill.

Output layout, under --out:

    .claude-plugin/marketplace.json   marketplace "ai-agents-lean"
    project-toolkit/                   the lean plugin

Install it in Claude Code:

    claude plugin marketplace add <out>
    claude plugin install project-toolkit@ai-agents-lean

Usage:

    uv run python scripts/build_lean_plugin.py --out <dir> [--source src/claude] [--json]

Exit codes:
  0  written.
  1  a SKILL.md has no frontmatter, its frontmatter is not a YAML mapping
     that PyYAML can load and compare, or setting the key would change
     another value or leave the key more than once; a
     SKILL.md or a hook file is not UTF-8,
     or --out or a file cannot be made, copied, written, or read for the
     digest. --out stays empty.
  2  bad arguments: no plugin manifest with a name at --source, a plugin name
     that is not a single folder name, --out is inside --source, --out is a
     file or a folder that is not empty, or the manifest or --out cannot be
     read.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import shutil
import sys
from pathlib import Path
from typing import TypeAlias

import yaml

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = REPO_ROOT / "src" / "claude"
MARKETPLACE_NAME = "ai-agents-lean"
KEY = "disable-model-invocation"
_KEY_LINE = re.compile(rf"^{re.escape(KEY)}\s*:.*$")
_SKIP = ("__pycache__", "*.pyc")
# A plugin name becomes a folder under --out, and cleanup removes that folder.
# Accept only one plain folder name, so no path can reach outside --out.
_PLUGIN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
HINT_PATTERN = re.compile(r"/plugin install project-toolkit@ai-agents(?![-\w])")
LEAN_HINT = f"/plugin install project-toolkit@{MARKETPLACE_NAME}"
HINT_FILES = ("hooks/hooks.json", "hooks/invoke_dispatch_claude.py")
_NO_OPENING_LINE = "no opening '---' line"
_NO_CLOSING_LINE = "no closing '---' line with the line ending of the opening line"
_NOT_YAML = "the frontmatter is not a YAML mapping that PyYAML can load and compare"
_DUPLICATE_KEY = f"setting {KEY} would leave the key in the frontmatter more than once"
_REWRITE_CHANGES = f"setting {KEY} would change or break other frontmatter values"
# PyYAML raises many types for a value it cannot build (`!!bool abc`: KeyError,
# `!!int ""`: IndexError) or for deep nesting (RecursionError). Each one means
# the frontmatter cannot be checked.
_LOAD_ERRORS = Exception
_IN_THE_WAY = "{out} already has {names}; nothing was written"

Summary = dict[str, str | int]
JsonValue: TypeAlias = "str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None"


class FrontmatterError(ValueError):
    """A source file is not UTF-8, or its frontmatter cannot be set safely.

    The message is `<rel>: <reason>` when a path is given, else `<reason>`.
    """

    def __init__(self, reason: str, rel: str = "") -> None:
        """Build the message from the reason and the optional relative path."""
        super().__init__(f"{rel}: {reason}" if rel else reason)


class PluginNameError(ValueError):
    """A plugin name is not a single folder name."""

    def __init__(self, shown_name: str) -> None:
        """Build the message from the repr of the rejected name."""
        super().__init__(f"plugin name {shown_name} is not a single folder name")


def set_user_started(text: str) -> str:
    """Return SKILL.md text with `disable-model-invocation: true` in its frontmatter.

    The opening and closing `---` lines start at column 0; trailing spaces
    are allowed. An existing key line is set to true. Otherwise the key goes
    on the last line of the frontmatter. The key line uses the indent of the
    first frontmatter line that is not blank and not a comment. The line
    ending of the opening `---` line (LF or CRLF) splits the text and ends
    the key line. Every other byte stays the same.

    Args:
        text: The SKILL.md text.

    Returns:
        The text with the key set to true.

    Raises:
        FrontmatterError: The text has no opening or no closing `---` line,
            or the rewrite fails a check in `_check_rewrite`.
    """
    newline = "\r\n" if text.split("\n", 1)[0].endswith("\r") else "\n"
    lines = text.split(newline)
    if not lines or lines[0].rstrip() != "---":
        raise FrontmatterError(_NO_OPENING_LINE)
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].rstrip() == "---")
    except StopIteration:
        raise FrontmatterError(_NO_CLOSING_LINE) from None
    body = [line for line in lines[1:end] if line.strip() and line.lstrip()[0] != "#"]
    indent = body[0][: len(body[0]) - len(body[0].lstrip())] if body else ""
    key_line = f"{indent}{KEY}: true"
    key_index = next(
        (
            i
            for i in range(1, end)
            if lines[i].startswith(indent) and _KEY_LINE.match(lines[i][len(indent) :])
        ),
        None,
    )
    # The final line break keeps a block scalar in the last key the same.
    before = newline.join([*lines[1:end], ""])
    if key_index is None:
        lines.insert(end, key_line)
        end += 1
    else:
        lines[key_index] = key_line
    _check_rewrite(before, newline.join([*lines[1:end], ""]))
    return newline.join(lines)


def _check_rewrite(before: str, after: str) -> None:
    """Check that the rewrite set the key to true and changed no other value.

    Args:
        before: The frontmatter text before the rewrite.
        after: The frontmatter text after the rewrite.

    Raises:
        FrontmatterError: `before` is not a mapping PyYAML can load and
            compare; `after` has the key twice (a quoted key, which a loader
            that keeps the first key reads as the old value); or `after` is
            not `before` with the key true (a value continued on a later line).
    """
    old = _load_mapping(before)
    try:
        new = yaml.safe_load(after)
        # `before` is a mapping, so a valid `after` is one too.
        keys = [key.value for key, _ in yaml.compose(after).value]
    except _LOAD_ERRORS:
        raise FrontmatterError(_REWRITE_CHANGES) from None
    if keys.count(KEY) > 1:
        raise FrontmatterError(_DUPLICATE_KEY)
    expected = {**old, KEY: True}
    if new != expected:
        raise FrontmatterError(_REWRITE_CHANGES)


def _load_mapping(text: str) -> dict[str, JsonValue]:
    """Load frontmatter text as a mapping; empty or comment-only text gives {}.

    Args:
        text: The frontmatter text.

    Returns:
        The loaded mapping.

    Raises:
        FrontmatterError: The text is not a mapping PyYAML can load and compare.
    """
    try:
        match yaml.safe_load(text):
            case None:
                return {}
            case loaded:
                # Unpacking a list or a scalar raises TypeError: not a mapping.
                mapping = {**loaded}
                # Comparing two separate loads raises RecursionError for an
                # anchor that refers to itself; the result is not needed.
                _ = mapping == yaml.safe_load(text)
                return mapping
    except _LOAD_ERRORS:
        raise FrontmatterError(_NOT_YAML) from None


def tree_digest(root: Path) -> str:
    """SHA-256 over every file's relative path and bytes, in sorted path order.

    Skips `__pycache__` folders and `.pyc` files, as the copy does, so bytecode
    that a hook writes later does not change the digest.

    Args:
        root: The folder to hash.

    Returns:
        The hex digest.
    """
    h = hashlib.sha256()
    files = (
        p
        for p in root.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    )
    for path in sorted(files):
        name = path.relative_to(root).as_posix().encode("utf-8")
        h.update(name + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def _owner(manifest: dict[str, JsonValue], default: str) -> str:
    """Return the manifest's `author.name` when it is a non-empty string, else `default`.

    Args:
        manifest: The parsed plugin manifest.
        default: The owner name when the manifest has no usable author name.

    Returns:
        The owner name.
    """
    author = manifest.get("author")
    name = author.get("name") if isinstance(author, dict) else None
    return name if isinstance(name, str) and name else default


def _read_utf8(path: Path, rel: str) -> str:
    """Return the file's text.

    Args:
        path: The file to read.
        rel: The path to show in an error message.

    Returns:
        The decoded text.

    Raises:
        FrontmatterError: The file is not UTF-8.
    """
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as exc:
        reason = f"not UTF-8 ({exc.reason})"
        raise FrontmatterError(reason, rel) from None


def _set_skill_user_started(skill_md: Path, rel: str) -> None:
    """Rewrite one SKILL.md in place.

    Args:
        skill_md: The SKILL.md to rewrite.
        rel: The path to show in an error message.

    Raises:
        FrontmatterError: The file is not UTF-8, or its frontmatter is
            missing, is not a YAML mapping, or cannot be set with a one-line
            rewrite.
    """
    raw = _read_utf8(skill_md, rel)
    try:
        lean_text = set_user_started(raw)
    except FrontmatterError as exc:
        raise FrontmatterError(str(exc), rel) from None
    skill_md.write_bytes(lean_text.encode("utf-8"))


def _rewrite_hints(staging: Path) -> int:
    """Point the reinstall hint in each hook file to the lean marketplace.

    Args:
        staging: The staged plugin folder.

    Returns:
        The number of hints rewritten.
    """
    hints = 0
    for rel in HINT_FILES:
        path = staging / rel
        if path.is_file():
            text, count = HINT_PATTERN.subn(LEAN_HINT, _read_utf8(path, rel))
            path.write_bytes(text.encode("utf-8"))
            hints += count
    return hints


def _stage(
    source: Path,
    out: Path,
    plugin_name: str,
    marketplace: dict[str, JsonValue],
    owned: list[Path],
) -> tuple[int, int]:
    """Copy the plugin, rewrite it, write the marketplace file, and move it in place.

    The staging and marketplace folders are made with an exclusive create
    and added to `owned`, so a caller removes only folders this call made,
    even when another build writes to the same `out` at the same time. The
    final rename can replace an empty plugin folder that appeared after the
    caller's check; it fails on a folder that is not empty.

    Args:
        source: The plugin root to copy.
        out: The output folder.
        plugin_name: The plugin folder name under `out`.
        marketplace: The marketplace manifest.
        owned: The folders this call made; this function adds to it.

    Returns:
        The count of skills set to user-started and the count of hints rewritten.
    """
    plugin_dir = out / plugin_name
    staging = out / f".{plugin_name}.partial"
    market_dir = out / ".claude-plugin"
    staging.mkdir()
    owned.append(staging)
    shutil.copytree(source, staging, ignore=shutil.ignore_patterns(*_SKIP), dirs_exist_ok=True)
    skills = sorted((staging / "skills").glob("*/SKILL.md"))
    for skill_md in skills:
        _set_skill_user_started(skill_md, skill_md.relative_to(staging).as_posix())
    hints = _rewrite_hints(staging)
    market_dir.mkdir()
    owned.append(market_dir)
    (market_dir / "marketplace.json").write_text(
        json.dumps(marketplace, indent=2) + "\n", encoding="utf-8"
    )
    staging.rename(plugin_dir)
    owned.remove(staging)
    owned.append(plugin_dir)
    return len(skills), hints


def build(source: Path, out: Path) -> Summary:
    """Write the lean marketplace under `out`.

    Make `out` when it is absent. On any failure, remove what this call wrote
    inside `out`, so `out` stays empty.

    Args:
        source: The plugin root.
        out: The output folder.

    Returns:
        The summary of what was written.

    Raises:
        PluginNameError: The plugin name is not a single folder name. Nothing is
            written.
        FileExistsError: `out` already has the plugin, staging, or marketplace
            folder. Nothing is written or removed.

    A SKILL.md or hook file that is not usable raises `FrontmatterError` from the
    helpers this function calls.
    """
    manifest = json.loads((source / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    plugin_name = manifest["name"]
    if not isinstance(plugin_name, str) or not _PLUGIN_NAME.fullmatch(plugin_name):
        raise PluginNameError(repr(plugin_name))
    out.mkdir(parents=True, exist_ok=True)
    plugin_dir = out / plugin_name
    staging = out / f".{plugin_name}.partial"
    market_dir = out / ".claude-plugin"
    existing = [p.name for p in (plugin_dir, staging, market_dir) if p.exists()]
    if existing:
        raise FileExistsError(_IN_THE_WAY.format(out=out, names=", ".join(existing)))
    description = (
        f"Lean profile of {plugin_name}: every skill is user-started, "
        "so the model's skill listing is empty. Agents are unchanged."
    )
    plugin_entry: dict[str, JsonValue] = {
        "name": plugin_name,
        "description": description,
        "source": f"./{plugin_name}",
    }
    marketplace: dict[str, JsonValue] = {
        "name": MARKETPLACE_NAME,
        "owner": {"name": _owner(manifest, plugin_name)},
        "plugins": [plugin_entry],
    }
    owned: list[Path] = []
    try:
        changed, hints = _stage(source, out, plugin_name, marketplace, owned)
        digest = tree_digest(plugin_dir)
    except BaseException:
        for path in owned:
            shutil.rmtree(path, ignore_errors=True)
        raise
    return {
        "plugin": plugin_name,
        "marketplace": MARKETPLACE_NAME,
        "plugin_dir": str(plugin_dir),
        "skills_user_started": changed,
        "install_hints_rewritten": hints,
        "plugin_tree_sha256": digest,
    }


def _check_source(source: Path) -> str:
    """Check the plugin manifest under `source`.

    Args:
        source: The plugin root.

    Returns:
        An error message, or an empty string when the manifest has a usable name.
    """
    manifest_path = source / ".claude-plugin" / "plugin.json"
    if not manifest_path.is_file():
        return f"no .claude-plugin/plugin.json under {source}"
    try:
        name = json.loads(manifest_path.read_text(encoding="utf-8")).get("name")
    except (ValueError, AttributeError):
        name = None
    if not isinstance(name, str) or not name:
        return f"{manifest_path} has no plugin name"
    if not _PLUGIN_NAME.fullmatch(name):
        return str(PluginNameError(repr(name)))
    return ""


def _check_out(out: Path, source: Path) -> str:
    """Check that `out` is absent or an empty folder, and is not inside `source`.

    An `out` inside `source` would make the copy copy itself.

    Args:
        out: The output folder.
        source: The plugin root.

    Returns:
        An error message, or an empty string when `out` can be used.
    """
    if out.resolve().is_relative_to(source.resolve()):
        return f"{out} is inside {source}"
    if out.exists() and not out.is_dir():
        return f"{out} is a file"
    if out.exists() and any(out.iterdir()):
        return f"{out} is not empty"
    return ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--out", required=True, type=Path, help="Output directory; must be absent or empty."
    )
    ap.add_argument(
        "--source", type=Path, default=DEFAULT_SOURCE, help="Plugin root (default: src/claude)."
    )
    ap.add_argument("--json", action="store_true", help="Print the summary as JSON.")
    args = ap.parse_args(argv)

    try:
        problem = _check_source(args.source) or _check_out(args.out, args.source)
    except OSError as exc:
        problem = str(exc)
    if problem:
        print(f"error: {problem}", file=sys.stderr)
        return EXIT_CONFIG
    try:
        summary = build(args.source, args.out)
    except (FrontmatterError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_LOGIC
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(
            f"Wrote {summary['plugin_dir']}: "
            f"{summary['skills_user_started']} skills set to user-started."
        )
        print(f"Install: claude plugin marketplace add {shlex.quote(str(args.out))}")
        print(f"         claude plugin install {summary['plugin']}@{summary['marketplace']}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
