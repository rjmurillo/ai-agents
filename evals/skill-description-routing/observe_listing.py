"""Observe which skill entries reach Claude Code with descriptions.

The routing runner uses `--no-session-persistence`, so its rows cannot carry the
session transcript. This observer reruns one cheap turn per arm and cap with
persistence on, reads the initial `skill_listing` attachment from the temporary
transcript, and writes the visibility map used for the report split.

Usage:
  uv run python observe_listing.py --arms arms.json --out listing-visibility.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "eval"))
sys.path.insert(0, str(REPO_ROOT / "evals" / "skill-description-routing"))

import route_cli  # noqa: E402
from _claude_cli import PROVIDER_LABEL, _ClaudeCLIProvider  # noqa: E402
from _cli_transport import run_cli  # noqa: E402

ENTRY_RE = re.compile(r"^- ([a-z0-9][a-z0-9-]{0,63})(?:: |$)")


def parse_listing_content(content: str) -> dict[str, bool]:
    """Return skill name to whether its entry carries a description.

    A multiline description continues on following lines. Only lines that start
    with the entry marker start a new entry, so those continuations do not
    matter here. A bare entry is exactly `- <name>` after trailing whitespace
    is removed; an entry with a description starts `- <name>: `.
    """
    visibility: dict[str, bool] = {}
    for raw_line in content.splitlines():
        line = raw_line.rstrip()
        match = ENTRY_RE.match(line)
        if not match:
            continue
        name = match.group(1)
        visibility[name] = line.startswith(f"- {name}: ")
    return visibility


def transcript_rows(profile: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in sorted(profile.glob("projects/**/*.jsonl")):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict):
                rows.append(row)
    return rows


def listing_attachment(profile: Path) -> dict[str, Any]:
    for row in transcript_rows(profile):
        attachment = row.get("attachment")
        if isinstance(attachment, dict) and attachment.get("type") == "skill_listing":
            return attachment
    raise RuntimeError("Claude CLI transcript held no skill_listing attachment")


def observe_one(
    *,
    catalog: dict[str, dict[str, str]],
    model: str,
    char_budget: int | None,
    timeout: float,
) -> dict[str, Any]:
    provider = _ClaudeCLIProvider(executable="claude", timeout=timeout)
    with tempfile.TemporaryDirectory(prefix="eval-listing-profile-") as profile_text:
        profile = Path(profile_text)
        credential = provider._resolve_credential("claude")
        env = provider._build_env(profile, credential, inherit=False)
        if char_budget:
            env["SLASH_COMMAND_TOOL_CHAR_BUDGET"] = str(char_budget)
        argv = [part for part in route_cli.argv(model) if part != "--no-session-persistence"]
        done = run_cli(
            argv,
            "ping",
            provider_label=PROVIDER_LABEL,
            env=env,
            timeout=timeout,
            prepare=route_cli.installer(catalog),
        )
        attachment = listing_attachment(profile)
    content = attachment.get("content")
    if not isinstance(content, str) or not content:
        raise RuntimeError("skill_listing attachment carried no content")
    visibility = parse_listing_content(content)
    missing = sorted(name for name in catalog if name not in visibility)
    init_events = [
        event
        for event in route_cli.stream_events(done.stdout)
        if event.get("type") == "system" and event.get("subtype") == "init"
    ]
    version = str(init_events[0].get("claude_code_version") or "") if init_events else ""
    return {
        "entries": {name: visibility[name] for name in sorted(visibility)},
        "shown": sum(visibility.values()),
        "name_only": len(visibility) - sum(visibility.values()),
        "missing_catalog_entries": missing,
        "skill_count": attachment.get("skillCount"),
        "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "claude_code_version": version,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--arms", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--model", default="claude-sonnet-5-5")
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument(
        "--char-budgets",
        nargs="*",
        type=int,
        default=[0, 80000],
        help="0 means the host default cap",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    arms = json.load(open(args.arms, encoding="utf-8"))
    result: dict[str, Any] = {
        "schema": "skill-listing-visibility-v1",
        "model": args.model,
        "observer": "claude-code skill_listing transcript attachment",
        "arms": {},
    }
    for arm_name in sorted(arms):
        arm_result: dict[str, Any] = {}
        for budget in args.char_budgets:
            label = "default" if budget == 0 else str(budget)
            arm_result[label] = observe_one(
                catalog=arms[arm_name],
                model=args.model,
                char_budget=None if budget == 0 else budget,
                timeout=args.timeout,
            )
        result["arms"][arm_name] = arm_result
    out = Path(args.out)
    out.write_text(
        json.dumps(result, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
