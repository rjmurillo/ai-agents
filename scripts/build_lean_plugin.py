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
  1  a SKILL.md has no frontmatter or is not UTF-8, or a file cannot be
     copied or written. --out stays empty.
  2  bad arguments: no plugin manifest with a name at --source, a plugin name
     that is not a single folder name, or --out is a file or a folder that is
     not empty.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = REPO_ROOT / "src" / "claude"
MARKETPLACE_NAME = "ai-agents-lean"
KEY = "disable-model-invocation"
_KEY_LINE = re.compile(rf"^{re.escape(KEY)}\s*:.*$")
_SKIP = ("__pycache__", "*.pyc")
# A plugin name becomes a folder under --out, and cleanup removes that folder.
# Accept only one plain folder name, so no path can reach outside --out.
_PLUGIN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
_HINT = re.compile(r"/plugin install project-toolkit@ai-agents(?![-\w])")
_LEAN_HINT = f"/plugin install project-toolkit@{MARKETPLACE_NAME}"
_HINT_FILES = ("hooks/hooks.json", "hooks/invoke_dispatch_claude.py")


class FrontmatterError(ValueError):
    """A SKILL.md has no YAML frontmatter block, or is not UTF-8."""


def set_user_started(text: str) -> str:
    """Return SKILL.md text with `disable-model-invocation: true` in its frontmatter.

    An existing key is set to true. Otherwise the key goes on the last line of
    the frontmatter. The body and the line endings do not change.
    """
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(newline)
    if not lines or lines[0].strip() != "---":
        raise FrontmatterError("no opening '---' line")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise FrontmatterError("no closing '---' line") from None
    for i in range(1, end):
        if _KEY_LINE.match(lines[i]):
            lines[i] = f"{KEY}: true"
            return newline.join(lines)
    lines.insert(end, f"{KEY}: true")
    return newline.join(lines)


def tree_digest(root: Path) -> str:
    """SHA-256 over every file's relative path and bytes, in sorted path order.

    Skips `__pycache__` folders and `.pyc` files, as the copy does, so bytecode
    that a hook writes later does not change the digest.
    """
    h = hashlib.sha256()
    files = (
        p
        for p in root.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    )
    for path in sorted(files):
        h.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0")
        h.update(hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def _owner(manifest: dict[str, Any], default: str) -> str:
    """The manifest's `author.name` when it is a non-empty string, else `default`."""
    author = manifest.get("author")
    name = author.get("name") if isinstance(author, dict) else None
    return name if isinstance(name, str) and name else default


def build(source: Path, out: Path) -> dict[str, Any]:
    """Write the lean marketplace under `out`. Return a summary dict.

    On any failure, remove what this call wrote, so `out` stays empty.
    """
    manifest = json.loads((source / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    plugin_name = manifest["name"]
    if not isinstance(plugin_name, str) or not _PLUGIN_NAME.fullmatch(plugin_name):
        raise ValueError(f"plugin name {plugin_name!r} is not a single folder name")
    plugin_dir = out / plugin_name
    staging = out / f".{plugin_name}.partial"
    market_dir = out / ".claude-plugin"
    marketplace = {
        "name": MARKETPLACE_NAME,
        "owner": {"name": _owner(manifest, plugin_name)},
        "plugins": [
            {
                "name": plugin_name,
                "description": f"Lean profile of {plugin_name}: every skill is user-started, "
                "so the model's skill listing is empty. Agents are unchanged.",
                "source": f"./{plugin_name}",
            }
        ],
    }
    changed = hints = 0
    try:
        shutil.copytree(source, staging, ignore=shutil.ignore_patterns(*_SKIP))
        for skill_md in sorted((staging / "skills").glob("*/SKILL.md")):
            rel = skill_md.relative_to(staging).as_posix()
            try:
                raw = skill_md.read_bytes().decode("utf-8")
                skill_md.write_bytes(set_user_started(raw).encode("utf-8"))
            except UnicodeDecodeError as exc:
                raise FrontmatterError(f"{rel}: not UTF-8 ({exc.reason})") from None
            except FrontmatterError as exc:
                raise FrontmatterError(f"{rel}: {exc}") from None
            changed += 1
        for rel in _HINT_FILES:
            path = staging / rel
            if path.is_file():
                text, n = _HINT.subn(_LEAN_HINT, path.read_bytes().decode("utf-8"))
                path.write_bytes(text.encode("utf-8"))
                hints += n
        market_dir.mkdir()
        (market_dir / "marketplace.json").write_text(
            json.dumps(marketplace, indent=2) + "\n", encoding="utf-8"
        )
        staging.rename(plugin_dir)
    except BaseException:
        for path in (staging, plugin_dir, market_dir):
            shutil.rmtree(path, ignore_errors=True)
        raise
    return {
        "plugin": plugin_name,
        "marketplace": MARKETPLACE_NAME,
        "plugin_dir": str(plugin_dir),
        "skills_user_started": changed,
        "install_hints_rewritten": hints,
        "plugin_tree_sha256": tree_digest(plugin_dir),
    }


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

    manifest_path = args.source / ".claude-plugin" / "plugin.json"
    if not manifest_path.is_file():
        print(f"error: no .claude-plugin/plugin.json under {args.source}", file=sys.stderr)
        return 2
    try:
        name = json.loads(manifest_path.read_text(encoding="utf-8")).get("name")
    except (ValueError, AttributeError):
        name = None
    if not isinstance(name, str) or not name:
        print(f"error: {manifest_path} has no plugin name", file=sys.stderr)
        return 2
    if not _PLUGIN_NAME.fullmatch(name):
        print(f"error: plugin name {name!r} is not a single folder name", file=sys.stderr)
        return 2
    if args.out.exists() and not args.out.is_dir():
        print(f"error: {args.out} is a file", file=sys.stderr)
        return 2
    if args.out.exists() and any(args.out.iterdir()):
        print(f"error: {args.out} is not empty", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        summary = build(args.source, args.out)
    except (FrontmatterError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(
            f"Wrote {summary['plugin_dir']}: "
            f"{summary['skills_user_started']} skills set to user-started."
        )
        print(f"Install: claude plugin marketplace add {args.out}")
        print(f"         claude plugin install {summary['plugin']}@{summary['marketplace']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
