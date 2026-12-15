"""Write an opt-in lean copy of the Claude Code plugin as a local marketplace.

The full `project-toolkit` plugin lists every skill name and description to
the model on each request. The lean copy sets `disable-model-invocation: true`
in the frontmatter of every `SKILL.md`. Claude Code then leaves the skills out
of the model's listing, so each request is smaller. Every skill stays in the
copy and the user can still start it with `/project-toolkit:<skill>`. Agents
and the plugin name do not change. In the hook files, the reinstall hint
`/plugin install project-toolkit@ai-agents` points to the lean marketplace.

The full plugin is the default install (ADR-064, amendment 2026-12-15). The
lean copy is for evaluations and for users who start each skill by name.

The limit: Claude Code refuses every `Skill` tool call for a toolkit skill,
and the refusal tells the model not to do the work another way. A step in a
skill or agent prompt that starts another skill stops there until the user
starts that skill. The refusal for `security-scan` on Claude Code 2.1.346
(2026-12-15), with `[...]` in place of each long dash in the host text:

    Skill project-toolkit:security-scan cannot be used with Skill tool due to
    disable-model-invocation. Ask the user to run
    /project-toolkit:security-scan themselves [...] it cannot be invoked via
    the Skill tool. Do not replicate this skill's workflow by other means
    [...] it is reserved for explicit user invocation.

At `9855c58d7d` (2026-12-15), 9 files under `src/claude` hold a
`Skill(skill="...")` call step, and those steps name 25 skills. In one
`/project-toolkit:test` run on 2026-12-15, on a lean copy built from
`e5aa2497f9` (2026-12-14), the model made 6 `Skill` calls and Claude Code
refused all 6.
`--help` prints a short form of this limit.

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
import json
import re
import shlex
import shutil
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from scripts.lean_copy import rewrite_hints, set_skill_user_started, tree_digest
from scripts.lean_frontmatter import FrontmatterError, JsonValue

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2

REPO_ROOT = _REPO
DEFAULT_SOURCE = REPO_ROOT / "src" / "claude"
MARKETPLACE_NAME = "ai-agents-lean"
# Shown by --help, where a user meets the limit before the build runs.
LIMIT_NOTE = (
    "Limit: in the lean copy, Claude Code refuses every Skill tool call for a "
    "toolkit skill and tells the model not to do the work another way. A step "
    "that starts another skill (in build, review, ship, test, spec) stops until "
    "you start that skill with /project-toolkit:<skill>. The full plugin is the "
    "default install. See docs/installation.md, Lean profile."
)
_SKIP = ("__pycache__", "*.pyc")
# A plugin name becomes a folder under --out, and cleanup removes that folder.
# Accept only one plain folder name, so no path can reach outside --out.
_PLUGIN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
HINT_PATTERN = re.compile(r"/plugin install project-toolkit@ai-agents(?![-\w])")
LEAN_HINT = f"/plugin install project-toolkit@{MARKETPLACE_NAME}"
HINT_FILES = ("hooks/hooks.json", "hooks/invoke_dispatch_claude.py")
_IN_THE_WAY = "{out} already has {names}; nothing was written"

Summary = dict[str, str | int]


class PluginNameError(ValueError):
    """A plugin name is not a single folder name."""

    def __init__(self, shown_name: str) -> None:
        """Build the message from the repr of the rejected name."""
        super().__init__(f"plugin name {shown_name} is not a single folder name")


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
        set_skill_user_started(skill_md, skill_md.relative_to(staging).as_posix())
    hints = rewrite_hints(staging, HINT_FILES, HINT_PATTERN, LEAN_HINT)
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
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], epilog=LIMIT_NOTE)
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
