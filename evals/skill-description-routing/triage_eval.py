"""Run SkillForge keyword triage on the routing-eval queries (issue #7800).

Usage: python3 triage_eval.py [--tree DIR] [--queries FILE] [--rows OUT.jsonl]

Builds a skill index over the .claude/skills directory of one checkout with
that checkout's discover_skills.py, then calls its triage_request on every
query. The index reads only that directory, so plugin and runtime roots on
this machine do not change the count. Prints the action counts and how often
the expected skill is the first recommended skill or any recommended skill.
HOME points at a temporary directory, so the run reads no user cache.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_QUERIES = Path(__file__).resolve().parent / "queries.json"
SCRIPTS_SUBDIR = Path("src") / "claude" / "skills" / "skillforge" / "scripts"


def load_modules(tree: Path) -> tuple[Any, Any]:
    saved = list(sys.path)
    sys.path.insert(0, str(tree / SCRIPTS_SUBDIR))
    try:
        import discover_skills
        import triage_skill_request
    finally:
        sys.path[:] = saved
    return discover_skills, triage_skill_request


def build_index(discover: Any, skills_dir: Path) -> dict[str, Any]:
    sources = [
        {
            "name": "custom",
            "path": skills_dir,
            "pattern": "*/[Ss][Kk][Ii][Ll][Ll].[Mm][Dd]",
            "priority": 1,
        }
    ]
    result = discover.discover_skills(sources=sources)
    if not result.success:
        raise SystemExit(f"discover_skills failed: {result.errors}")
    index: dict[str, Any] = result.data
    return index


def run(tree: Path, queries_path: Path) -> list[dict[str, Any]]:
    saved_home = os.environ.get("HOME")
    with tempfile.TemporaryDirectory() as home:
        os.environ["HOME"] = home
        try:
            return _run_with_home(tree, queries_path)
        finally:
            if saved_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = saved_home


def _run_with_home(tree: Path, queries_path: Path) -> list[dict[str, Any]]:
    """Index the tree's skills and triage every query. HOME is already isolated."""
    discover, triage = load_modules(tree)
    index = build_index(discover, tree / ".claude" / "skills")
    triage.load_skill_index = lambda: index
    rows = []
    for item in json.loads(queries_path.read_text(encoding="utf-8")):
        result = triage.triage_request(item["query"])
        details = result.data.get("details", {}) if result.success else {}
        recommended = details.get("recommended_skills") or details.get("recommended_chain") or []
        rows.append(
            {
                "id": item["id"],
                "skill": item["skill"],
                "action": result.data.get("action") if result.success else "ERROR",
                "recommended": recommended,
                "skills_indexed": len(index.get("skills", [])),
            }
        )
    return rows


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    actions = collections.Counter(r["action"] for r in rows)
    first = sum(1 for r in rows if r["recommended"][:1] == [r["skill"]])
    anywhere = sum(1 for r in rows if r["skill"] in r["recommended"])
    return {
        "queries": len(rows),
        "actions": dict(sorted(actions.items())),
        "expected_first": first,
        "expected_any": anywhere,
        "skills_indexed": rows[0]["skills_indexed"] if rows else 0,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tree", type=Path, default=REPO_ROOT, help="checkout to test")
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES)
    parser.add_argument("--rows", type=Path, help="write one JSON row per query")
    args = parser.parse_args(argv)
    rows = run(args.tree.resolve(), args.queries.resolve())
    if args.rows:
        args.rows.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(json.dumps(summarize(rows), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
