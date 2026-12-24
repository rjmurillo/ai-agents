#!/usr/bin/env python3
"""Give every pytest split leg of one run the same durations map (issue #7835).

`scripts/ci/pytest_module_split.py` puts each test module on exactly one leg
only while all legs read the same map. The legs start minutes apart, and each
one used to restore the newest cached map. A push to main that saved a new map
in between left the legs on two maps. On PR #8160 (run 49997705728, 2026-12-17)
726 of 2872 modules then ran on no leg, the plugin scanner pin test among them,
and the required check passed.

`resolve` runs on each leg before the restore. It names the newest map saved on
main before this workflow run was created, so legs and reruns agree without a
job the matrix would have to wait for (ADR-101 requirement 1). A rerun of one leg
after GitHub evicted that map, or after CACHES_PER_PAGE newer maps, can still get
another one; `check` then fails, and a rerun of all jobs repairs it.

`check` runs in the coverage job, which the required check needs. It fails when
the legs report different maps, whatever the cause.

Exit codes: 0 ok, 1 the legs disagree or a leg reported no map, 2 config,
3 GitHub did not answer the lookup.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[2]

try:
    from scripts.ci import run_pytest_partition as runner
    from scripts.ci.consecutive_breach import MAIN_REF, Fetch, PriorStateError, gh_fetch
    from scripts.testing.duration_render import escape_command_data
except ModuleNotFoundError:  # pragma: no cover - exercised via direct file execution
    sys.path.insert(0, str(_PROJECT_ROOT))
    from scripts.ci import run_pytest_partition as runner
    from scripts.ci.consecutive_breach import MAIN_REF, Fetch, PriorStateError, gh_fetch
    from scripts.testing.duration_render import escape_command_data

KEY_PREFIX = "pytest-split-durations-"
# One page is enough: main held 27 maps, about a day of pushes, on 2026-12-24.
CACHES_PER_PAGE = 100


def newest_key_before(caches: Sequence[Mapping[str, str]], created_at: str) -> str:
    """The key of the newest durations map saved on main before ``created_at``.

    Returns:
        The cache key, or an empty string when no map is old enough.
    """
    cutoff = datetime.fromisoformat(created_at)
    saved = [
        (datetime.fromisoformat(cache["created_at"]), cache["key"])
        for cache in caches
        if cache["key"].startswith(KEY_PREFIX) and cache["ref"] == MAIN_REF
    ]
    return max((entry for entry in saved if entry[0] < cutoff), default=(cutoff, ""))[1]


def resolve_key(repository: str, run_id: str, fetch: Fetch = gh_fetch) -> str:
    """Ask GitHub when this run was created, then pick its map.

    The creation time stays the same on every attempt, so a rerun of one failed
    leg reads the map the other legs already used.
    """
    run = json.loads(fetch(f"repos/{repository}/actions/runs/{run_id}"))
    listing = json.loads(
        fetch(
            f"repos/{repository}/actions/caches?key={KEY_PREFIX}&ref={MAIN_REF}"
            f"&sort=created_at&direction=desc&per_page={CACHES_PER_PAGE}"
        )
    )
    return newest_key_before(listing["actions_caches"], run["created_at"])


def _resolve(env: Mapping[str, str]) -> int:
    missing = [n for n in ("GITHUB_REPOSITORY", "GITHUB_RUN_ID", "GITHUB_OUTPUT") if not env.get(n)]
    if missing:
        print(f"::error title=pytest-split::missing environment: {', '.join(missing)}")
        return 2
    try:
        key = resolve_key(env["GITHUB_REPOSITORY"], env["GITHUB_RUN_ID"])
    except (PriorStateError, ValueError, KeyError, TypeError) as exc:
        # Stop this leg now. With an empty key it would run by path hash, pass, and
        # then fail `check`, which only a rerun of every job repairs.
        detail = escape_command_data(str(exc))
        print(
            "::error title=pytest-split::could not resolve the durations map "
            f"({type(exc).__name__}): {detail}. Rerun the failed jobs."
        )
        return 3
    print(f"durations map: {key or 'none'}")
    with Path(env["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        output.write(f"key={key}\n")
    return 0


def check_legs(artifacts: Path) -> list[str]:
    """What is wrong with the maps the legs reported; empty when all legs agree."""
    digests: dict[str, str] = {}
    problems: list[str] = []
    for partition in runner.split_names():
        path = artifacts / runner.leg_digest_name(partition)
        digest = path.read_text(encoding="utf-8").strip() if path.is_file() else ""
        if digest:
            digests[partition] = digest
        else:
            problems.append(f"{partition} reported no durations map in {path.name}")
    if len(set(digests.values())) > 1:
        used = ", ".join(f"{leg}={digest}" for leg, digest in digests.items())
        problems.append(f"the split legs used different durations maps: {used}")
    return problems


def _check(artifacts: Path) -> int:
    problems = check_legs(artifacts)
    for problem in problems:
        print(
            f"::error title=pytest-split::{problem}. Some test modules may have run on no "
            "leg. Rerun all jobs of this run, not only the failed ones."
        )
    if problems:
        return 1
    shared = (artifacts / runner.leg_digest_name(runner.split_names()[0])).read_text("utf-8")
    print(f"every split leg used the same durations map: {shared.strip()}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("resolve", help="write this run's cache key to GITHUB_OUTPUT")
    check = commands.add_parser("check", help="fail when the legs used different maps")
    check.add_argument("--artifacts", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "resolve":
        return _resolve(os.environ)
    return _check(args.artifacts)


if __name__ == "__main__":
    raise SystemExit(main())
