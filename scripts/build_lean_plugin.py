"""Write an opt-in lean copy of the Claude Code plugin as a local marketplace.

The full `project-toolkit` plugin lists every skill name and description to
the model on each request. The lean copy sets `disable-model-invocation: true`
in the frontmatter of every `SKILL.md`. Claude Code then leaves the skills out
of the model's listing, so each request is smaller. Every skill stays in the
copy and the user can still start it with `/project-toolkit:<skill>`. Agents,
hooks, and the plugin name do not change.

The cost: the model cannot start a skill with the `Skill` tool. A skill whose
steps tell the model to start another skill stops at that step and asks the
user to type the command.

Output layout, under --out:

    .claude-plugin/marketplace.json   marketplace "ai-agents-lean"
    project-toolkit/                   the lean plugin

Install it in Claude Code:

    claude plugin marketplace add <out>
    claude plugin install project-toolkit@ai-agents-lean

Usage:

    uv run python scripts/build_lean_plugin.py --out <dir> [--source src/claude] [--json]

Exit codes: 0 written; 1 a SKILL.md has no frontmatter (--out stays
empty); 2 bad arguments (no plugin at --source, or --out is not empty).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = REPO_ROOT / "src" / "claude"
MARKETPLACE_NAME = "ai-agents-lean"
KEY = "disable-model-invocation"
_KEY_LINE = re.compile(rf"^{re.escape(KEY)}\s*:.*$")


class FrontmatterError(ValueError):
    """A SKILL.md has no YAML frontmatter block."""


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
    """SHA-256 over every file's relative path and bytes, in sorted path order."""
    h = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        h.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0")
        h.update(hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def build(source: Path, out: Path) -> dict:
    """Write the lean marketplace under `out`. Return a summary dict."""
    manifest = json.loads((source / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    plugin_name = manifest["name"]
    plugin_dir = out / plugin_name
    staging = out / f".{plugin_name}.partial"
    shutil.copytree(source, staging, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    changed = 0
    try:
        for skill_md in sorted((staging / "skills").glob("*/SKILL.md")):
            raw = skill_md.read_bytes().decode("utf-8")
            try:
                skill_md.write_bytes(set_user_started(raw).encode("utf-8"))
            except FrontmatterError as exc:
                raise FrontmatterError(
                    f"{skill_md.relative_to(staging).as_posix()}: {exc}"
                ) from None
            changed += 1
    except FrontmatterError:
        shutil.rmtree(staging)
        raise
    staging.rename(plugin_dir)
    marketplace = {
        "name": MARKETPLACE_NAME,
        "owner": {"name": "rjmurillo"},
        "plugins": [
            {
                "name": plugin_name,
                "description": f"Lean profile of {plugin_name}: every skill is user-started, "
                "so the model's skill listing is empty. Agents and hooks are unchanged.",
                "source": f"./{plugin_name}",
            }
        ],
    }
    (out / ".claude-plugin").mkdir()
    (out / ".claude-plugin" / "marketplace.json").write_text(
        json.dumps(marketplace, indent=2) + "\n", encoding="utf-8"
    )
    return {
        "plugin": plugin_name,
        "marketplace": MARKETPLACE_NAME,
        "plugin_dir": str(plugin_dir),
        "skills_user_started": changed,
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

    if not (args.source / ".claude-plugin" / "plugin.json").is_file():
        print(f"error: no .claude-plugin/plugin.json under {args.source}", file=sys.stderr)
        return 2
    if args.out.exists() and any(args.out.iterdir()):
        print(f"error: {args.out} is not empty", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        summary = build(args.source, args.out)
    except FrontmatterError as exc:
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
